import html
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from main import processQuery

app = FastAPI()
TEMPLATE = Path("index.html").read_text(encoding="utf-8")


class QueryReq(BaseModel):
    prompt: str


def render_table(title, stats_by_format):
    if not stats_by_format:
        return ""

    columns = list(next(iter(stats_by_format.values())).keys())
    header_cells = ["<th>Format</th>"]
    for col in columns:
        label = col.replace("_", " ").title()
        header_cells.append(f"<th>{html.escape(label)}</th>")

    body_rows = []
    for fmt, values in stats_by_format.items():
        cells = [f"<td><strong>{html.escape(str(fmt))}</strong></td>"]
        for col in columns:
            cells.append(f"<td>{html.escape(str(values.get(col, '')))}</td>")
        body_rows.append(f"<tr>{''.join(cells)}</tr>")

    return (
        f"<h3>{html.escape(title)}</h3>"
        f"<figure><table>"
        f"<thead><tr>{''.join(header_cells)}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody>"
        f"</table></figure>"
    )


def render_result(res):
    if not res:
        return "<article><p>Could not interpret that query. Try a matchup like <em>Rohit vs Cummins</em>.</p></article>"

    if not isinstance(res, dict):
        return f"<article><p>{html.escape(str(res))}</p></article>"

    mode = res.get("mode", "")
    if mode == "ERROR":
        msg = res.get("message", "Could not process query.")
        return f"<article><p><strong>Error:</strong> {html.escape(msg)}</p></article>"

    parts = []
    if mode == "PVP":
        parts.append(f"<h2>{html.escape(res['batter'])} vs {html.escape(res['bowler'])}</h2>")
        parts.append(render_table("Batting", res.get("batting", {})))
        parts.append(render_table("Bowling", res.get("bowling", {})))
    elif mode == "PVG":
        parts.append(f"<h2>{html.escape(res['player'])} at {html.escape(res['venue'])}</h2>")
        parts.append(render_table("Batting", res.get("batting", {})))
        parts.append(render_table("Bowling", res.get("bowling", {})))

    summary = str(res.get("summary", "")).strip()
    if summary:
        summary_html = html.escape(summary).replace("\n", "<br>")
        parts.append(f"<article><p>{summary_html}</p></article>")

    return "\n".join(parts)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(prompt: str = ""):
    q = prompt.strip()

    if q:
        try:
            result_html = render_result(processQuery(q))
        except Exception as e:
            err_text = str(e)
            if "503" in err_text or "UNAVAILABLE" in err_text:
                msg = "Gemini API is temporarily busy (503). Please try again in a few seconds."
            else:
                msg = f"Something went wrong: {err_text}"
            result_html = f"<article><p><strong>Error:</strong> {html.escape(msg)}</p></article>"
    else:
        result_html = "<p>Try a matchup (<em>Rohit vs Cummins</em>), a venue (<em>Kohli at Wankhede</em>), or a general cricket question.</p>"

    return (
        TEMPLATE
        .replace("__QUERY__", html.escape(q, quote=True))
        .replace("__RESULTS__", result_html)
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/query")
def query_stats(req: QueryReq):
    return processQuery(req.prompt)