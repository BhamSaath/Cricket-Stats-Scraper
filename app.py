import html
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from main import processQuery


app = FastAPI()

class QueryReq(BaseModel):
    prompt: str


TERMINAL_CSS = """
body {
  background: #0d1117;
  color:#e6edf3;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  max-width: 820px;
  margin:40px auto;
  padding: 0 20px;
}
h1 { font-size:1.1rem; color: #3fb950; margin-bottom: 16px; }
form { display: flex; gap:8px; align-items: center; margin-bottom:20px; }
.prompt-prefix { color: #3fb950; font-weight:bold; }
input[type="text"] {
    flex: 1;
    background:#161b22;
    color: #e6edf3;
    border: 1px solid #30363d;
    padding: 10px 12px;
    font-family: inherit;
    font-size:0.95rem;
}
button {
    background:#238636;
    color: #fff;
    border:none;
    padding: 10px 16px;
    font-family:inherit;
    cursor: pointer;
}

pre {
    background: #161b22;
    border:1px solid #30363d;
    padding: 16px;
    overflow-x: auto;
    white-space: pre-wrap;
    line-height:1.5;
}
.hint { color:#8b949e; font-size: 0.85rem; }
a { color: #58a6ff; }
"""


history = []
MAX_HIST=20


def format_result(res):
    if not isinstance(res, dict):
        return str(res)

    lines=[]
    mode = res.get('mode')
    if mode:
        lines.append(f"[{mode}]")


    summary = None
    for k,v in res.items():
        if k=='mode':
            continue
        if k == 'summary':
            summary = str(v).strip()
            continue

        label=k.replace('_',' ').title()
        if isinstance(v, dict):
            lines.append(f"\n{label}")
            for sk, sv in v.items():
                lines.append(f"  {sk.replace('_', ' ').title():<16}: {sv}")
        elif isinstance(v,list):
            lines.append(f"{label:<16}: " + ", ".join(str(x) for x in v))
        else:
            lines.append(f"{label:<16}: {v}")

    # put summary at the bottom so paragraph breaks render properly
    if summary:
        if lines:
            lines.append("")
        lines.append(summary)

    return "\n".join(lines)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(prompt: str="", clear: int = 0):
    if clear:
        history.clear()
        return RedirectResponse(url="/",status_code=303)

    q=prompt.strip()
    if q:
        try:
            res = processQuery(q)
            out=format_result(res)
        except Exception as e:
            out = f"Error: {e}"

        history.append((q,out))
        # cap history so memory doesnt grow forever
        if len(history)>MAX_HIST:
            history.pop(0)

        return RedirectResponse(url="/", status_code=303)


    if history:
        blocks = []
        for q, out in reversed(history):
            blocks.append(f"> {q}\n\n{out}")
        screen = ("\n\n" + "-"*60 + "\n\n").join(blocks)
    else:
        screen="Ask a matchup or venue question above (ex: Kohli vs Bumrah)."

    safe_screen = html.escape(screen)


    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Cricket Stats</title>
  <style>{TERMINAL_CSS}</style>
</head>
<body>
    <h1>Cricket Stats</h1>
    <form method="get" action="/">
      <span class="prompt-prefix">&gt;</span>
      <input type="text" name="prompt" placeholder="Kohli vs Bumrah" autofocus>
      <button type="submit">Run</button>
    </form>
    <pre>{safe_screen}</pre>
    <p class="hint">
        <a href="/?clear=1">Clear history</a> &middot; <a href="/docs">API docs</a>
    </p>
</body>
</html>"""



@app.get("/health")
def health():
    return {"status":"ok"}

@app.post("/query")
def query_stats(req: QueryReq):
    return processQuery(req.prompt)