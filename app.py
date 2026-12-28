"""Flask status page displaying outages for a chosen service."""
from __future__ import annotations
import os
from pathlib import Path
from flask import Flask, jsonify, render_template, request
from outages import DEFAULT_CSV_PATH, analyze_checks
app = Flask(__name__)
CSV_PATH = Path(os.environ.get("CHECKS_CSV_PATH", str(DEFAULT_CSV_PATH)))
ANALYSIS = analyze_checks(CSV_PATH)
@app.route("/")
def index():
    service_names = list(ANALYSIS.services.keys())
    selected_service = request.args.get("service", service_names[0] if service_names else "")
    summary = ANALYSIS.services.get(selected_service)
    status_code = 200

    if service_names and summary is None:
        selected_service = service_names[0]
        summary = ANALYSIS.services[selected_service]
        status_code = 404
    return (
        render_template(
            "index.html",
            services=service_names,
            selected_service=selected_service,
            summary=summary,
            repeated_rows=ANALYSIS.repeated_rows,
            longest_outage=ANALYSIS.longest_outage,
        ),
        status_code,
    )
@app.route("/api/outages")
def api_outages():
    service = request.args.get("service")
    if service is not None:
        summary = ANALYSIS.services.get(service)
        if summary is None:
            return jsonify({"error": f"Unknown service: {service}"}), 404
        return jsonify(summary.to_dict())
    return jsonify(
        {
            "repeated_rows": ANALYSIS.repeated_rows,
            "longest_outage": (
                ANALYSIS.longest_outage.to_dict() if ANALYSIS.longest_outage else None
            ),
            "services": {
                name: summary.to_dict() for name, summary in ANALYSIS.services.items()
            },
        }
    )
@app.route("/health")
def health():
    return jsonify({"status": "ok"})
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)