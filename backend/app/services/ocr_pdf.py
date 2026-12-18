"""PDF text extraction and OCR pipeline for digital PDFs, scanned PDFs, and images."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
import pypdf
import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageFilter, ImageStat


SWIFT_VISION_OCR_SCRIPT = r"""
import Foundation
import Vision
import AppKit

guard CommandLine.arguments.count > 1 else {
    fputs("Missing image path\n", stderr)
    exit(1)
}

let imagePath = CommandLine.arguments[1]
guard let nsImage = NSImage(contentsOfFile: imagePath),
      let cgImage = nsImage.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    fputs("Could not load image\n", stderr)
    exit(2)
}

func performOCR(level: VNRequestTextRecognitionLevel) throws -> [[String: Any]] {
    var observations: [[String: Any]] = []
    let request = VNRecognizeTextRequest { req, err in
        if let err = err {
            fputs("Vision error: \(err.localizedDescription)\n", stderr)
            return
        }
        guard let results = req.results as? [VNRecognizedTextObservation] else { return }
        for obs in results {
            if let top = obs.topCandidates(1).first {
                let box = obs.boundingBox
                observations.append([
                    "text": top.string,
                    "confidence": Double(top.confidence),
                    "y": Double(box.origin.y),
                    "x": Double(box.origin.x)
                ])
            }
        }
    }
    request.recognitionLevel = level
    request.usesLanguageCorrection = true
    request.usesCPUOnly = true
    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try handler.perform([request])
    return observations
}

do {
    var observations: [[String: Any]] = []
    do {
        observations = try performOCR(level: .accurate)
    } catch {
        observations = try performOCR(level: .fast)
    }
    let sorted = observations.sorted { a, b in
        let ay = a["y"] as? Double ?? 0
        let by = b["y"] as? Double ?? 0
        if abs(ay - by) > 0.012 {
            return ay > by
        }
        let ax = a["x"] as? Double ?? 0
        let bx = b["x"] as? Double ?? 0
        return ax < bx
    }
    let data = try JSONSerialization.data(withJSONObject: sorted, options: [])
    if let jsonStr = String(data: data, encoding: .utf8) {
        print(jsonStr)
    }
} catch {
    fputs("Vision perform error: \(error.localizedDescription)\n", stderr)
    exit(3)
}
"""


@dataclass
class ExtractionTextResult:
    text: str
    ocr_engine: str
    is_scanned: bool
    ocr_confidence: float | None
    page_count: int
    quality_warnings: list[str] = field(default_factory=list)
    error: str | None = None


def get_available_ocr_engines() -> list[str]:
    engines: list[str] = ["pdf_text"]
    if shutil.which("tesseract"):
        engines.append("pytesseract")
    if sys.platform == "darwin" and shutil.which("swift"):
        engines.append("apple_vision_ocr")
    return engines


def _assess_image_quality(image: Image.Image) -> tuple[float, list[str]]:
    """Estimate image legibility using resolution, contrast, and edge sharpness."""
    warnings: list[str] = []
    width, height = image.size
    gray = image.convert("L")
    stat = ImageStat.Stat(gray)
    stddev = stat.stddev[0] if stat.stddev else 0.0

    # Simple edge energy check for blur detection
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_stat = ImageStat.Stat(edges)
    edge_mean = edge_stat.mean[0] if edge_stat.mean else 0.0

    quality_factor = 1.0
    if width < 700 or height < 700:
        warnings.append(f"Low image resolution ({width}x{height}px) may reduce OCR accuracy.")
        quality_factor *= 0.80
    if stddev < 28:
        warnings.append("Low contrast scan detected (washed-out or faded document).")
        quality_factor *= 0.82
    if edge_mean < 6.5:
        warnings.append("Image appears blurry or out of focus.")
        quality_factor *= 0.78

    return round(max(0.3, min(1.0, quality_factor)), 3), warnings


def _run_tesseract_ocr(image_path: Path) -> tuple[str, float | None, str | None]:
    try:
        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
            data = pytesseract.image_to_data(rgb, output_type=pytesseract.Output.DICT)
            words: list[str] = []
            confs: list[float] = []
            last_line = None
            for i, word in enumerate(data.get("text", [])):
                cleaned = (word or "").strip()
                line_num = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
                if cleaned:
                    if last_line is not None and line_num != last_line:
                        words.append("\n")
                    words.append(cleaned)
                    last_line = line_num
                    try:
                        conf_val = float(data["conf"][i])
                        if conf_val >= 0:
                            confs.append(conf_val / 100.0)
                    except (ValueError, TypeError):
                        pass

            text = " ".join(words).replace(" \n ", "\n").strip()
            avg_conf = round(sum(confs) / len(confs), 3) if confs else None
            return text, avg_conf, None
    except Exception as exc:
        return "", None, f"Tesseract OCR failed: {exc}"


def _get_vision_ocr_binary() -> Path | None:
    """Compile the tiny macOS Vision OCR helper once and reuse it for fast (~0.2s) OCR."""
    bin_path = Path(tempfile.gettempdir()) / "invoiceguard_vision_ocr_v1"
    if bin_path.is_file():
        return bin_path
    with tempfile.TemporaryDirectory() as tmpdir:
        src = Path(tmpdir) / "vision_ocr.swift"
        src.write_text(SWIFT_VISION_OCR_SCRIPT, encoding="utf-8")
        env = os.environ.copy()
        env["CLANG_MODULE_CACHE_PATH"] = tmpdir
        env["HOME"] = tmpdir
        proc = subprocess.run(
            ["swiftc", "-O", "-module-cache-path", tmpdir, str(src), "-o", str(bin_path)],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            check=False,
        )
        if proc.returncode == 0 and bin_path.is_file():
            return bin_path
    return None


def _run_apple_vision_ocr(image_path: Path) -> tuple[str, float | None, str | None]:
    """Use macOS Vision framework via cached binary (or swift fallback) when tesseract is unavailable."""
    script_file = None
    try:
        cached_bin = _get_vision_ocr_binary()
        if cached_bin is not None:
            proc = subprocess.run(
                [str(cached_bin), str(image_path)],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        else:
            with tempfile.NamedTemporaryFile("w", suffix=".swift", delete=False) as tf:
                tf.write(SWIFT_VISION_OCR_SCRIPT)
                script_file = tf.name

            with tempfile.TemporaryDirectory() as cache_dir:
                env = os.environ.copy()
                env["CLANG_MODULE_CACHE_PATH"] = cache_dir
                env["HOME"] = cache_dir
                proc = subprocess.run(
                    ["swift", "-module-cache-path", cache_dir, script_file, str(image_path)],
                    capture_output=True,
                    text=True,
                    timeout=45,
                    env=env,
                    check=False,
                )
        if proc.returncode != 0:
            err = (proc.stderr or "").strip() or f"Swift exit code {proc.returncode}"
            return "", None, f"Apple Vision OCR failed: {err}"

        raw_out = proc.stdout.strip()
        if not raw_out:
            return "", 0.0, None

        blocks = json.loads(raw_out)
        lines: list[str] = []
        confs: list[float] = []
        current_y: float | None = None
        current_row: list[str] = []

        for item in blocks:
            txt = str(item.get("text", "")).strip()
            if not txt:
                continue
            y = float(item.get("y", 0.0))
            conf = item.get("confidence")
            if isinstance(conf, (int, float)):
                confs.append(float(conf))

            if current_y is None or abs(y - current_y) <= 0.012:
                current_row.append(txt)
                if current_y is None:
                    current_y = y
            else:
                lines.append("  ".join(current_row))
                current_row = [txt]
                current_y = y

        if current_row:
            lines.append("  ".join(current_row))

        avg_conf = round(sum(confs) / len(confs), 3) if confs else None
        return "\n".join(lines), avg_conf, None
    except Exception as exc:
        return "", None, f"Apple Vision OCR error: {exc}"
    finally:
        if script_file and os.path.exists(script_file):
            try:
                os.remove(script_file)
            except OSError:
                pass


def _ocr_image(image_path: Path) -> tuple[str, str, float | None, list[str], str | None]:
    """Run available OCR engine on an image and combine with image quality assessment."""
    with Image.open(image_path) as img:
        quality_factor, quality_warnings = _assess_image_quality(img)

    if shutil.which("tesseract"):
        text, raw_conf, err = _run_tesseract_ocr(image_path)
        engine = "pytesseract"
    elif sys.platform == "darwin" and shutil.which("swift"):
        text, raw_conf, err = _run_apple_vision_ocr(image_path)
        engine = "apple_vision_ocr"
    else:
        return (
            "",
            "none",
            None,
            quality_warnings,
            "No OCR engine available. Install tesseract-ocr to extract text from scanned documents.",
        )

    if err:
        return text, engine, raw_conf, quality_warnings, err

    if raw_conf is not None:
        combined_conf = round(max(0.05, min(0.99, raw_conf * quality_factor)), 3)
    else:
        combined_conf = round(0.65 * quality_factor, 3) if text.strip() else 0.0

    if not text.strip():
        quality_warnings.append("OCR produced no readable text from the image.")

    return text, engine, combined_conf, quality_warnings, None


def extract_text_from_document(file_path: Path, mime_type: str) -> ExtractionTextResult:
    """Extract text from a PDF (embedded text first, OCR fallback) or image."""
    if mime_type == "application/pdf":
        return _extract_from_pdf(file_path)
    return _extract_from_image(file_path)


def _extract_from_image(file_path: Path) -> ExtractionTextResult:
    text, engine, conf, warnings, err = _ocr_image(file_path)
    return ExtractionTextResult(
        text=text,
        ocr_engine=engine,
        is_scanned=True,
        ocr_confidence=conf,
        page_count=1,
        quality_warnings=warnings,
        error=err,
    )


def _extract_from_pdf(file_path: Path) -> ExtractionTextResult:
    pages_text: list[str] = []
    page_count = 0

    try:
        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            for page in pdf.pages:
                txt = page.extract_text(layout=True) or page.extract_text() or ""
                if txt.strip():
                    pages_text.append(txt.strip())
    except Exception:
        # Fallback to pypdf text extraction
        try:
            reader = pypdf.PdfReader(str(file_path))
            page_count = len(reader.pages)
            for page in reader.pages:
                txt = page.extract_text() or ""
                if txt.strip():
                    pages_text.append(txt.strip())
        except Exception as exc:
            return ExtractionTextResult(
                text="",
                ocr_engine="none",
                is_scanned=False,
                ocr_confidence=0.0,
                page_count=0,
                error=f"Failed to parse PDF document: {exc}",
            )

    combined_text = "\n\n".join(pages_text).strip()
    if len(combined_text) >= 40:
        return ExtractionTextResult(
            text=combined_text,
            ocr_engine="pdf_text",
            is_scanned=False,
            ocr_confidence=0.98,
            page_count=max(page_count, 1),
        )

    # Scanned PDF fallback: render pages via pypdfium2 and run OCR
    ocr_texts: list[str] = []
    ocr_confs: list[float] = []
    all_warnings: list[str] = ["PDF contains little or no embedded text; running OCR on rendered pages."]
    used_engine = "none"

    try:
        pdf_doc = pdfium.PdfDocument(str(file_path))
        page_count = len(pdf_doc)
        with tempfile.TemporaryDirectory() as tmpdir:
            for idx in range(min(page_count, 5)):
                page = pdf_doc[idx]
                bitmap = page.render(scale=200 / 72)
                pil_image = bitmap.to_pil()
                img_path = Path(tmpdir) / f"page_{idx + 1}.png"
                pil_image.save(img_path)
                p_text, p_engine, p_conf, p_warnings, p_err = _ocr_image(img_path)
                used_engine = p_engine
                all_warnings.extend(p_warnings)
                if p_err:
                    return ExtractionTextResult(
                        text="\n\n".join(ocr_texts),
                        ocr_engine=used_engine,
                        is_scanned=True,
                        ocr_confidence=None,
                        page_count=page_count,
                        quality_warnings=list(dict.fromkeys(all_warnings)),
                        error=p_err,
                    )
                if p_text.strip():
                    ocr_texts.append(p_text.strip())
                if p_conf is not None:
                    ocr_confs.append(p_conf)
    except Exception as exc:
        return ExtractionTextResult(
            text=combined_text,
            ocr_engine=used_engine,
            is_scanned=True,
            ocr_confidence=0.0,
            page_count=max(page_count, 1),
            quality_warnings=all_warnings,
            error=f"Scanned PDF rendering failed: {exc}",
        )

    avg_conf = round(sum(ocr_confs) / len(ocr_confs), 3) if ocr_confs else 0.0
    return ExtractionTextResult(
        text="\n\n".join(ocr_texts).strip(),
        ocr_engine=used_engine,
        is_scanned=True,
        ocr_confidence=avg_conf,
        page_count=max(page_count, 1),
        quality_warnings=list(dict.fromkeys(all_warnings)),
    )
