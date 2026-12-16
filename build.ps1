$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$env:PYTHONNOUSERSITE=1
foreach ($name in "format","metadata") {
    if ((Get-Item "build\$name.bin").Length -ne 16) { throw "Invalid $name resource" }
}
$ff=python -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
$dnd=python -c "import pathlib, tkinterdnd2; print(pathlib.Path(tkinterdnd2.__file__).parent / 'tkdnd' / 'win-x64')"
if ($LASTEXITCODE -or !$ff -or !$dnd) { throw "Install requirements.txt first" }
python -m PyInstaller --onefile --windowed --name WaveMP3 --distpath dist/v1.6 --specpath build --icon "$PWD\wave.ico" --add-data "$PWD\wave.ico;." --add-data "$PWD\build\format.bin;." --add-data "$PWD\build\metadata.bin;." --add-data "$dnd;tkinterdnd2/tkdnd/win-x64" --add-binary "$ff;." --exclude-module imageio_ffmpeg --exclude-module numpy --exclude-module PIL --log-level WARN main.py
exit $LASTEXITCODE



