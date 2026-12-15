"""Flask application for the TCDSL compiler playground."""

from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from source.tcdsl import compile_source


ROOT = Path(__file__).resolve().parent
app = Flask(__name__)


@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/css/<path:filename>")
def styles(filename: str):
    return send_from_directory(ROOT / "css", filename)


@app.get("/js/<path:filename>")
def scripts(filename: str):
    return send_from_directory(ROOT / "js", filename)


@app.post("/api/compile")
def api_compile():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    source = payload.get("source")
    inputs = payload.get("inputs", [])
    run = payload.get("run", False)
    if not isinstance(source, str):
        return jsonify({"error": "'source' must be a string."}), 400
    if not isinstance(inputs, list) or not all(isinstance(value, (str, int, float, bool)) for value in inputs):
        return jsonify({"error": "'inputs' must be an array of scalar values."}), 400
    if not isinstance(run, bool):
        return jsonify({"error": "'run' must be a boolean."}), 400

    return jsonify(compile_source(source, inputs, run=run))


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "compiler": "TCDSL"})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
