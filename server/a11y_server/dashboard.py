"""Prefab views. Every string that came from a web page or a model goes through ui()."""
from __future__ import annotations

from prefab_ui.actions import Fetch, OpenLink, ShowToast
from prefab_ui.actions.custom import CallHandler
from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    Alert, AlertDescription, AlertTitle, Badge, Button, Card, CardContent, CardDescription,
    CardHeader, CardTitle, Column, DataTable, DataTableColumn, ExpandableRow, Grid, Heading,
    Metric, Muted, Progress, Ring, Row, Switch, Tab, Tabs, Text,
)
from prefab_ui.components.charts import BarChart, ChartSeries, LineChart, PieChart
from prefab_ui.components.control_flow import If

from .audit import CATEGORIES, SEVERITY_ORDER
from .text import ui

STATUS_LABEL = {"open": "Open", "in_progress": "In progress", "fixed": "Fixed", "wont_fix": "Won't fix"}
SEVERITY_BADGE = {"critical": "destructive", "serious": "warning", "moderate": "info", "minor": "secondary"}
JSON_HEADERS = {"Content-Type": "application/json", "X-A11y-Action": "1"}


def _grade(score: int) -> tuple[str, str]:
    return ("Good", "success") if score >= 85 else ("Needs work", "warning") if score >= 60 else ("Poor", "destructive")


def _action(url: str, body: dict, done: str):
    """POST to the server, then reload so the page shows what is really stored."""
    return Fetch.post(
        url, body=body, headers=JSON_HEADERS,
        on_success=[ShowToast(done, variant="success"), CallHandler("reload")],
        on_error=ShowToast("Not done: {{ $error }}. Reload the page; you may need the owner link from the server console.", variant="error"),
    )


def build_dashboard(reports: list[dict], approvals: list[dict], selected_id: str | None = None,
                    *, base_url: str = "", owner: bool = False, link_query: str = "") -> PrefabApp:
    reports = sorted(reports, key=lambda r: r["id"])
    pending = [a for a in approvals if a["status"] == "pending"]
    selected = next((r for r in reports if r["id"] == selected_id), reports[-1] if reports else None)

    def report_link(report_id: str) -> str:
        return f"{base_url}/dashboard?report={report_id}{link_query}"

    # what-if state: one switch per finding of the selected report
    state = {}
    if selected:
        for i, _ in enumerate(selected["findings"]):
            state[f"fix_{i}"] = False

    with PrefabApp(title="AccessBridge dashboard", state=state, css_class="max-w-5xl mx-auto p-4",
                   css=[".pf-tabs-list{flex-wrap:wrap !important;height:auto !important}"],
                   js_actions={"reload": "() => { setTimeout(() => window.location.reload(), 900); }"}) as app:
        with Column(gap=5):
            with Row(gap=3, align="center", justify="between", css_class="flex-wrap"):
                with Column(gap=1):
                    Heading("AccessBridge dashboard")
                    Muted("Accessibility reports saved on this computer")
                Badge("Owner: can approve changes" if owner else "View only", variant="success" if owner else "secondary")

            for a in pending:
                with Card(css_class="border-2 border-amber-500"):
                    with CardHeader():
                        CardTitle(ui(f"Approval needed: delete {a['report_id']}"))
                        CardDescription(ui(f"“{a['title']}” · requested {a['requested_at']} by the agent. This cannot be undone."))
                    with CardContent():
                        if owner:
                            with Row(gap=3):
                                Button("Approve delete", variant="destructive", on_click=_action(f"{base_url}/api/approvals/{a['id']}", {"decision": "approve"}, "Report deleted"))
                                Button("Deny", variant="outline", on_click=_action(f"{base_url}/api/approvals/{a['id']}", {"decision": "deny"}, "Kept. Nothing was deleted."))
                        else:
                            Muted("Only the owner can decide. Open the owner link printed in the server console.")

            if not reports:
                with Card():
                    with CardHeader():
                        CardTitle("No reports yet")
                        CardDescription("Ask the agent: “Audit https://example.com, save the report and show it on the dashboard.”")
                return app

            with Grid(columns={"default": 2, "md": 4}, gap=3):
                with Card():
                    with CardContent():
                        Metric(label="Reports", value=len(reports), description=f"{len({r['url'] for r in reports})} pages")
                with Card():
                    with CardContent():
                        Metric(label="Average score", value=round(sum(r["score"] for r in reports) / len(reports)), description="out of 100")
                with Card():
                    with CardContent():
                        Metric(label="Critical problems", value=sum(r["counts"]["critical"] for r in reports), description="across all reports")
                with Card():
                    with CardContent():
                        Metric(label="Still open", value=sum(r["status"] in ("open", "in_progress") for r in reports), description=f"{len(pending)} waiting for approval")

            with Tabs(value="report"):
                with Tab("This report", value="report"):
                    _report_tab(selected, owner, base_url)
                with Tab("Problems", value="problems"):
                    _problems_tab(selected)
                with Tab("What if I fix it?", value="whatif"):
                    _whatif_tab(selected)
                with Tab("Trends", value="trends"):
                    _trends_tab(reports, selected)
                with Tab("All reports", value="all"):
                    DataTable(
                        columns=[DataTableColumn(key="id", header="ID", sortable=True), DataTableColumn(key="title", header="Title", sortable=True),
                                 DataTableColumn(key="score", header="Score", sortable=True), DataTableColumn(key="status", header="Status", sortable=True),
                                 DataTableColumn(key="updated", header="Updated", sortable=True)],
                        rows=[{"id": r["id"], "title": ui(r["title"]), "score": r["score"], "status": STATUS_LABEL.get(r["status"], ui(r["status"])), "updated": r["updated_at"]} for r in reports],
                        search=True, paginated=True, page_size=10,
                        on_row_click=OpenLink(report_link("{{ $event.id }}")) if base_url else None,
                    )
                    Muted("Click a row to open that report." if base_url else "Ask the agent to show a report by its ID.")
    return app


def _report_tab(r: dict, owner: bool, base_url: str) -> None:
    grade, variant = _grade(r["score"])
    with Column(gap=4, css_class="pt-4"):
        with Card():
            with CardHeader():
                CardTitle(ui(f"{r['id']} · {r['title']}"))
                CardDescription(ui(f"{r['url']} · audited {r['audited_at']} · version {r['version']}"))
            with CardContent():
                with Row(gap=6, align="center", css_class="flex-wrap"):
                    Ring(value=r["score"], label=str(r["score"]), variant=variant, size="lg", thickness=12)
                    with Column(gap=2):
                        with Row(gap=2, css_class="flex-wrap"):
                            Badge(grade, variant=variant)
                            Badge(STATUS_LABEL.get(r["status"], ui(r["status"])), variant="outline")
                            for s in SEVERITY_ORDER:
                                if r["counts"].get(s):
                                    Badge(f"{r['counts'][s]} {s}", variant=SEVERITY_BADGE[s])
                        if r.get("readability"):
                            Text(f"Reading level: {r['readability']['label']} (Flesch {r['readability']['flesch_reading_ease']})")
                        else:
                            Text("Reading level: not calculated (too little English text)")
        if r["note"]:
            with Alert():
                AlertTitle("Note")
                AlertDescription(ui(r["note"]))
        for warning in r.get("warnings", []):
            with Alert(variant="warning"):
                AlertTitle("Incomplete check")
                AlertDescription(ui(warning))
        if owner:
            with Row(gap=2, align="center", css_class="flex-wrap"):
                Muted("Set status:")
                for key, label in STATUS_LABEL.items():
                    Button(label, variant="default" if key == r["status"] else "outline", size="sm",
                           on_click=_action(f"{base_url}/api/reports/{r['id']}/status", {"status": key}, f"Status set to {label}"))
        Muted("Automatic checks find only some accessibility problems. A score of 100 does not prove a page is accessible.")


def _detail(f: dict) -> Column:
    # defer=True keeps these out of the surrounding layout; they belong to the table row only.
    lines = [Text(ui("Fix: " + f["how_to_fix"]), defer=True)] + [Muted(ui("Found: " + e), defer=True) for e in f["examples"]]
    return Column(children=lines, gap=1, defer=True)


def _problems_tab(r: dict) -> None:
    with Column(gap=4, css_class="pt-4"):
        if not r["findings"]:
            with Alert(variant="success"):
                AlertTitle("No problems found by the automatic checks")
                AlertDescription("A manual check with a keyboard and a screen reader is still worthwhile.")
            return
        by_category = [{"category": c, "problems": sum(f["count"] for f in r["findings"] if f["category"] == c)} for c in CATEGORIES]
        by_severity = [{"severity": s, "count": r["counts"][s]} for s in SEVERITY_ORDER if r["counts"].get(s)]
        with Grid(columns={"default": 1, "md": 2}, gap=3):
            with Card():
                with CardHeader():
                    CardTitle("Where the problems are")
                with CardContent():
                    BarChart(data=by_category, series=[ChartSeries(data_key="problems", label="Problems")], x_axis="category", height=260, animate=False)
            with Card():
                with CardHeader():
                    CardTitle("How serious they are")
                with CardContent():
                    PieChart(data=by_severity, data_key="count", name_key="severity", inner_radius=55, show_legend=True, height=260, animate=False)
        DataTable(
            columns=[DataTableColumn(key="severity", header="Severity", sortable=True), DataTableColumn(key="title", header="Problem", sortable=True),
                     DataTableColumn(key="count", header="Count", sortable=True), DataTableColumn(key="wcag", header="WCAG", sortable=True)],
            rows=[ExpandableRow(
                {"severity": f["severity"], "title": f["title"], "count": f["count"], "wcag": f["wcag"]},
                detail=_detail(f),
            ) for f in r["findings"]],
            search=True,
        )


def _whatif_tab(r: dict) -> None:
    with Column(gap=3, css_class="pt-4"):
        if not r["findings"]:
            Text("Nothing to fix.")
            return
        Muted("Switch on the problems you plan to fix to see the projected score. Nothing is saved or changed.")
        total = sum(f["penalty"] for f in r["findings"])
        fixed = " + ".join(f"(fix_{i} ? {f['penalty']} : 0)" for i, f in enumerate(r["findings"]))
        remaining = f"({total} - ({fixed}))"
        projected = f"(({remaining}) >= 100 ? 0 : (100 - ({remaining})) | round)"
        with Row(gap=4, align="center"):
            Text(f"Now: {r['score']}")
            Text("Projected: {{ " + projected + " }}", css_class="text-2xl font-bold")
        Progress(value="{{ " + projected + " }}", variant="success")
        for i, f in enumerate(r["findings"]):
            Switch(name=f"fix_{i}", label=ui(f"{f['title']} (+{f['penalty']:g})"))


def _trends_tab(reports: list[dict], selected: dict) -> None:
    history = sorted((r for r in reports if r["url"] == selected["url"]), key=lambda r: (r["audited_at"], r["id"]))
    with Column(gap=4, css_class="pt-4"):
        with Card():
            with CardHeader():
                CardTitle("Score of each saved report")
            with CardContent():
                BarChart(data=[{"report": r["id"], "score": r["score"]} for r in reports[-20:]], series=[ChartSeries(data_key="score", label="Score")], x_axis="report", height=240)
        if len(history) < 2:
            Muted("Audit and save this page again after changes to see its progress here.")
            return
        before, after = history[-2], history[-1]
        old, new = {f["rule"] for f in before["findings"]}, {f["rule"] for f in after["findings"]}
        titles = {f["rule"]: f["title"] for r in (before, after) for f in r["findings"]}
        with Card():
            with CardHeader():
                CardTitle("Progress on this page")
                CardDescription(f"{before['id']} → {after['id']}")
            with CardContent():
                with Column(gap=3):
                    Metric(label="Score now", value=after["score"], delta=after["score"] - before["score"])
                    Text(ui("Fixed: " + (", ".join(titles[x] for x in sorted(old - new)) or "nothing yet")))
                    Text(ui("New: " + (", ".join(titles[x] for x in sorted(new - old)) or "none")))
                    LineChart(data=[{"report": r["id"], "score": r["score"]} for r in history], series=[ChartSeries(data_key="score", label="Score")], x_axis="report", height=220)
