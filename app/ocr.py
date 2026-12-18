from rapidocr_onnxruntime import RapidOCR

_ocr_engine = None

def _get_engine() -> RapidOCR:
    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = RapidOCR()
    return _ocr_engine

def extract_text(data: bytes) -> str:
    if not data:
        return ""
    engine = _get_engine()
    result, _ = engine(data)
    if not result:
        return ""
    lines = [item[1] for item in result if len(item) >= 2 and item[1].strip()]
    return "\n".join(lines)
