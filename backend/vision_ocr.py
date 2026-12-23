"""100% Offline Windows WinRT Screen OCR + AI Screen Analyzer for J.A.R.V.I.S."""

import os
import subprocess
from typing import Optional

from . import automator

_OCR_PS1 = r"""
param([string]$ImgPath)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { exit 0 }
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$res = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
Write-Output $res.Text
""".strip()


def extract_text_from_image(img_path: str) -> str:
    """Run native offline Windows.Media.Ocr on a PNG/JPEG file and return extracted text."""
    if not os.path.isfile(img_path):
        return ""
    ps_path = os.path.join(os.path.dirname(os.path.abspath(img_path)), "_winrt_ocr_helper.ps1")
    try:
        with open(ps_path, "w", encoding="utf-8") as f:
            f.write(_OCR_PS1)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_path, os.path.abspath(img_path)],
            capture_output=True,
            text=True,
            timeout=12,
            creationflags=flags,
        )
        return (res.stdout or "").strip()
    except Exception:
        return ""


def capture_and_read_screen() -> tuple[str, str, Optional[str]]:
    """Capture a desktop screenshot, run WinRT OCR, and return (shot_filename, extracted_text, window_title)."""
    win_title = automator.get_active_window_title()
    shot_path = automator.take_screenshot()
    fname = os.path.basename(shot_path) if shot_path else ""
    text = extract_text_from_image(shot_path) if shot_path else ""
    return fname, text, win_title
