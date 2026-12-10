import pandas as pd
import plotly.graph_objects as go


def build_forecast_chart(product_name: str, fc_result: dict, lang: str, demand_shift_pct: int = 0) -> go.Figure:
    chart_df = fc_result["forecast_df"]
    fig = go.Figure()

    if fc_result["status"] == "insufficient_data":
        chart_df = chart_df.loc[:, ~chart_df.columns.duplicated()].copy()
        chart_df = chart_df.reset_index(drop=True)
        fig.add_trace(go.Bar(
            x=chart_df["ds"], y=chart_df["actual"],
            name="Actual Sales" if lang == "English" else "සැබෑ විකුණුම්",
            marker_color="#10B981",
        ))
        fig.update_layout(
            dragmode=False,
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#9CA3AF", size=11), height=300,
            margin=dict(l=10, r=10, t=24, b=24),
            xaxis=dict(fixedrange=True),
            yaxis=dict(fixedrange=True),
        )
        return fig

    last_actual_date = chart_df.loc[chart_df["actual"].notna(), "ds"].max()
    display_start = last_actual_date - pd.Timedelta(days=45)
    plot_df = chart_df[chart_df["ds"] >= display_start].copy()

    past_part = plot_df[plot_df["ds"] <= last_actual_date]
    future_part = plot_df[plot_df["ds"] > last_actual_date].copy()

    multiplier = 1.0 + (demand_shift_pct / 100.0)
    sim_yhat = future_part["yhat"] * multiplier
    sim_upper = future_part["yhat_upper"] * multiplier
    sim_lower = future_part["yhat_lower"] * multiplier

    fig.add_trace(go.Scatter(
        x=pd.concat([future_part["ds"], future_part["ds"][::-1]]),
        y=pd.concat([sim_upper, sim_lower[::-1]]),
        fill="toself", fillcolor="rgba(16, 185, 129, 0.16)",
        line=dict(color="rgba(255,255,255,0)"), hoverinfo="skip",
        name="Range" if lang == "English" else "පරාසය",
    ))
    fig.add_trace(go.Scatter(
        x=past_part["ds"], y=past_part["actual"], mode="lines+markers",
        name="Actual" if lang == "English" else "සැබෑ",
        line=dict(color="#E5E7EB", width=1.8), marker=dict(size=3.8, color="#22D3EE"),
    ))
    fc_label = "Forecast" if lang == "English" else "අනාවැකිය"
    if demand_shift_pct != 0:
        fc_label += f" ({demand_shift_pct:+d}%)"
    fig.add_trace(go.Scatter(
        x=future_part["ds"], y=sim_yhat, mode="lines",
        name=fc_label, line=dict(color="#10B981", width=2.8, dash="dash"),
    ))
    fig.add_vline(x=last_actual_date, line_width=1, line_dash="dot", line_color="#6B7280")

    fig.update_layout(
        hovermode="x unified",
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#9CA3AF", size=11), height=300,
        margin=dict(l=8, r=8, t=34, b=16),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="#D1D5DB")),
        yaxis=dict(
            title="Units/day" if lang == "English" else "ඒකක",
            gridcolor="rgba(55,65,81,0.45)",
            zerolinecolor="#374151",
            fixedrange=True,
        ),
        xaxis=dict(gridcolor="rgba(55,65,81,0.25)", fixedrange=True),
    )
    return fig


def build_stock_vs_demand_chart(rec_df: pd.DataFrame, forecast_days: int, lang: str, has_stock: bool) -> go.Figure:
    top_df = rec_df.nlargest(15, "predicted_sales").sort_values("predicted_sales", ascending=True)
    fig = go.Figure()
    if has_stock:
        fig.add_trace(go.Bar(
            name="On Hand" if lang == "English" else "දැනට තොගය",
            y=top_df["product"], x=top_df["current_stock"], orientation="h",
            marker_color="#4B5563",
        ))
    fig.add_trace(go.Bar(
        name=f"Next {forecast_days}d Demand" if lang == "English" else f"දින {forecast_days} ඉල්ලුම",
        y=top_df["product"], x=top_df["predicted_sales"], orientation="h",
        marker_color="#10B981",
    ))
    fig.update_layout(
        barmode="group",
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#9CA3AF", size=12), height=390,
        margin=dict(l=12, r=16, t=36, b=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="#D1D5DB")),
        xaxis=dict(gridcolor="rgba(55,65,81,0.45)", zerolinecolor="#374151", fixedrange=True),
        yaxis=dict(fixedrange=True),
    )
    return fig


def build_budget_donut_chart(rec_df: pd.DataFrame, lang: str) -> go.Figure:
    order_df = rec_df[rec_df["est_order_cost_lkr"] > 0].nlargest(10, "est_order_cost_lkr")
    fig = go.Figure()
    if order_df.empty:
        msg = "No unit price data" if lang == "English" else "ඒකක මිල දත්ත නොමැත"
        fig.add_annotation(text=msg, showarrow=False, font=dict(size=13, color="#9CA3AF"))
    else:
        fig.add_trace(go.Pie(
            labels=order_df["product"], values=order_df["est_order_cost_lkr"], hole=0.62,
            marker=dict(
                colors=["#10B981", "#06B6D4", "#F59E0B", "#8B5CF6", "#34D399", "#22D3EE", "#FB7185", "#60A5FA"],
                line=dict(color="#111827", width=2),
            ),
            textinfo="percent", textfont=dict(color="#FFFFFF", size=11),
            hovertemplate="<b>%{label}</b><br>%{value:,.0f} (%{percent})<extra></extra>",
        ))
    fig.update_layout(
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#9CA3AF", size=12), height=390,
        margin=dict(l=16, r=16, t=20, b=24),
        legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5, font=dict(color="#D1D5DB")),
    )
    return fig