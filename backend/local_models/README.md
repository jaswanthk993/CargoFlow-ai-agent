# Local AI Models Directory

CargoFlow AI runs **100% locally** without external cloud APIs:

1. **Built-in Local OCR (`rapidocr-onnxruntime`):**
   - Installed directly inside `backend/.venv` with local ONNX model weights.
   - Automatically extracts text from `.png`, `.jpg`/`.jpeg`, and scanned image-only `.pdf` files completely offline.

2. **Built-in Deterministic Local Mode (`AI_PROVIDER=local`):**
   - Requires zero external model servers or downloads.
   - Powers document classification, field normalization, cross-document validation, evidence-backed investigation, resolution planning, communication drafts, and evidence-gated verification offline.

3. **Optional Local LLM Weights (GGUF / Ollama):**
   - Place downloaded `.gguf` model files here if running `llama-server` (`llama.cpp`) locally:
     ```powershell
     llama-server -m .\backend\local_models\your-model.gguf --port 8080
     ```
     Then set `AI_PROVIDER=local_openai` and `LOCAL_AI_BASE_URL=http://127.0.0.1:8080/v1` in `backend/.env`.
   - Or if using **Ollama** locally (`ollama pull qwen2.5:7b`), set `AI_PROVIDER=ollama` and `OLLAMA_MODEL=qwen2.5:7b` in `backend/.env`.
