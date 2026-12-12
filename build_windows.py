"""Freeze the Windows application and bundle its runtime in a per-user MSI."""

import hashlib
from importlib.metadata import distribution
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen
import xml.etree.ElementTree as ET
from uuid import UUID, uuid5
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
WIX = BUILD / "wix-5.0.2"
PAYLOAD = BUILD / "app" / "Project Dashboard"
COMPONENT_NAMESPACE = UUID("5cc7bc89-a7fd-40d0-b71b-0e9771aeb154")


def prepare_wix():
    """Fetch verified build tools into the ignored build directory on first use."""
    packages = (
        ("wix", WIX, "tools/net6.0/any/wix.dll",
         "f30ef0c74e2a986126539c5780be93ac24e8136eaf723b1937b26272703ae173"),
        ("wixtoolset.ui.wixext", WIX / "ui", "wixext5/WixToolset.UI.wixext.dll",
         "5ef2c707614b9f70b6bbadd2d4abcb4124efee215e9b16bfbc80113079a604c7"),
    )
    for package, target, entry, digest in packages:
        if (target / entry).is_file():
            continue
        url = f"https://api.nuget.org/v3-flatcontainer/{package}/5.0.2/{package}.5.0.2.nupkg"
        with urlopen(url, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"Unexpected NuGet package hash for {package}.")
        with ZipFile(BytesIO(data)) as archive:
            archive.extractall(target)


def describe_payload():
    """Keep per-user component keys and paths stable across upgrades."""
    xml = ET.Element("Wix", xmlns="http://wixtoolset.org/schemas/v4/wxs")
    fragment = ET.SubElement(xml, "Fragment")
    install = ET.SubElement(fragment, "DirectoryRef", Id="INSTALLFOLDER")
    group = ET.SubElement(fragment, "ComponentGroup", Id="DashboardPayload")

    def add_directory(path, parent):
        relative = path.relative_to(PAYLOAD).as_posix()
        guid = uuid5(COMPONENT_NAMESPACE, relative)
        directory = parent
        if path != PAYLOAD:
            directory = ET.SubElement(parent, "Directory", Id="dir" + guid.hex, Name=path.name)
        component = ET.SubElement(directory, "Component", Id="cmp" + guid.hex, Guid=str(guid))
        ET.SubElement(group, "ComponentRef", Id=component.get("Id"))
        ET.SubElement(component, "RegistryValue", Root="HKCU", Key=r"Software\Thursday Software\Project Dashboard\Components",
                      Name=guid.hex, Value="1", Type="integer", KeyPath="yes")
        ET.SubElement(component, "RemoveFolder", Id="rm" + guid.hex, On="uninstall")
        for item in sorted(path.iterdir()):
            if item.is_dir():
                add_directory(item, directory)
            else:
                file = ET.SubElement(component, "File", Source=str(item))
                if item == PAYLOAD / "Project Dashboard.exe":
                    file.set("Id", "DashboardExe")

    add_directory(PAYLOAD, install)
    output = BUILD / "payload.wxs"
    ET.indent(xml)
    ET.ElementTree(xml).write(output, encoding="utf-8", xml_declaration=True)
    return output


def main():
    root = ROOT
    gh = shutil.which("gh.exe")
    if not gh or sys.platform != "win32":
        raise SystemExit("Build on Windows with GitHub CLI installed.")
    if hashlib.sha256(Path(gh).read_bytes()).hexdigest() != "cd79f16203f1fbe56937c4c96e2b6eadd10549418dcb241d91576ac77af0ac8b":
        raise SystemExit("Expected the verified GitHub CLI 2.96.0 x64 binary. Check the release before updating the hash.")
    if not shutil.which("dotnet"):
        raise SystemExit("Install the x64 .NET 8 runtime on the build PC.")
    prepare_wix()

    python = Path(sys.base_prefix)
    yaml = distribution("PyYAML")
    license_path = next(file for file in yaml.files if file.name == "LICENSE")
    resources = [
        (root / "dashboard.ico", "."),
        (root / "LICENSE", "licenses/project-dashboard"),
        (root / "github-cli-LICENSE.txt", "licenses"),
        (python / "LICENSE.txt", "licenses/python"),
        (yaml.locate_file(license_path), "licenses/pyyaml"),
    ]
    for license_file in (python / "tcl").glob("*/license.terms"):
        resources.append((license_file, f"licenses/{license_file.parent.name}"))

    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed",
        "--noupx", "--name", "Project Dashboard", "--icon", str(root / "dashboard.ico"),
        "--specpath", "build", "--workpath", "build/work", "--distpath", "build/app",
        "--add-binary", f"{gh}:.",
    ]
    for source, target in resources:
        command.extend(["--add-data", f"{source}:{target}"])
    subprocess.run([*command, "dashboard.pyw"], cwd=root, check=True)
    subprocess.run([
        "dotnet", str(WIX / "tools/net6.0/any/wix.dll"), "build", "-arch", "x64",
        "-ext", str(WIX / "ui/wixext5/WixToolset.UI.wixext.dll"),
        "-intermediateFolder", "build/msi", "-pdbtype", "none",
        "installer.wxs", str(describe_payload()), "-out", "dist/Project Dashboard.msi",
    ], cwd=root, check=True)


if __name__ == "__main__":
    main()
