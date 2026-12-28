from flask import Flask, render_template, request
from analysis import load_checks, find_outages

app = Flask(__name__)
CSV_PATH = "checks.csv"

@app.route("/")
def index():
    checks, repeated_rows = load_checks(CSV_PATH)
    services = sorted({row["service"] for row in checks})
    selected = request.args.get("service", services[0] if services else "")
    outages = find_outages(checks, interval_minutes=10, min_failed_checks=4)
    selected_outages = [o for o in outages if o["service"] == selected]
    return render_template(
        "index.html",
        services=services,
        selected=selected,
        outages=selected_outages,
        repeated_rows=repeated_rows,
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
