import folium
import geopandas as gpd


RISK_COLORS = [
    "#E53935",  # 고위험 (≥q75)
    "#FF9800",  # 위험   (q50~q75)
    "#FDD835",  # 주의   (q50*0.9~q50)
    "#8BC34A",  # 양호   (q50*0.8~q50*0.9)
    "#43A047",  # 안전   (<q50*0.8)
]

FACILITY_STYLE = {
    "CCTV(고우선)": {"color": "darkred",  "icon": "camera",         "prefix": "fa"},
    "CCTV":        {"color": "red",      "icon": "camera",         "prefix": "fa"},
    "횡단보도":    {"color": "blue",     "icon": "road",           "prefix": "fa"},
    "과속방지턱":  {"color": "orange",   "icon": "exclamation-triangle", "prefix": "fa"},
    "스쿨존지정":  {"color": "purple",   "icon": "graduation-cap", "prefix": "fa"},
}

LEGEND_ITEMS = [
    (RISK_COLORS[0], "고위험 (상위 25%)"),
    (RISK_COLORS[1], "위험 (50~75%)"),
    (RISK_COLORS[2], "주의"),
    (RISK_COLORS[3], "양호"),
    (RISK_COLORS[4], "안전"),
]


def _risk_color(risk: float, q50: float, q75: float) -> str:
    if risk >= q75:
        return RISK_COLORS[0]
    elif risk >= q50:
        return RISK_COLORS[1]
    elif risk >= q50 * 0.9:
        return RISK_COLORS[2]
    elif risk >= q50 * 0.8:
        return RISK_COLORS[3]
    return RISK_COLORS[4]


def make_choropleth(
    gdf: gpd.GeoDataFrame,
    q50: float,
    q75: float,
    tile: str = "CartoDB positron",
) -> folium.Map:
    """위험도 Choropleth 지도 반환 (시설물 마커 미포함)."""
    cy_mean = gdf["cy"].mean()
    cx_mean = gdf["cx"].mean()
    center = [cy_mean if cy_mean == cy_mean else 37.45, cx_mean if cx_mean == cx_mean else 127.18]

    m = folium.Map(location=center, zoom_start=14, tiles=tile)

    def style_fn(feature):
        risk = feature["properties"].get("final_risk") or 0
        color = _risk_color(risk, q50, q75)
        return {
            "fillColor": color,
            "color": "#555",
            "weight": 0.5,
            "fillOpacity": 0.75,
        }

    folium.GeoJson(
        gdf.__geo_interface__,
        style_function=style_fn,
        tooltip=folium.GeoJsonTooltip(
            fields=["gid", "blockType", "final_risk", "facility_rec"],
            aliases=["격자ID", "토지이용", "위험도", "권고시설"],
            localize=True,
        ),
        popup=folium.GeoJsonPopup(
            fields=["gid", "blockType", "base_risk", "ref_risk", "final_risk", "facility_rec"],
            aliases=["격자ID", "토지이용", "기본위험도", "참조위험도", "최종위험도", "권고시설"],
            localize=True,
        ),
        name="위험도 격자",
    ).add_to(m)

    return m


def add_facility_markers(
    m: folium.Map,
    gdf: gpd.GeoDataFrame,
    selected_facilities: list[str],
) -> None:
    """선택된 시설물 마커를 지도에 추가 (레이어 그룹별)."""
    for facility in selected_facilities:
        style = FACILITY_STYLE.get(facility, {"color": "gray", "icon": "info-sign", "prefix": "glyphicon"})
        layer = folium.FeatureGroup(name=facility, show=True)

        mask = gdf["facility_rec"].str.contains(facility, na=False, regex=False)
        subset = gdf[mask]

        for _, row in subset.iterrows():
            tooltip_txt = (
                f"{row['gid']} / {row['blockType']} / "
                f"위험도 {row['final_risk']:.3f} / {row['facility_rec']}"
            )
            popup_html = (
                f"<b>{row['gid']}</b><br>"
                f"토지이용: {row['blockType']}<br>"
                f"기본위험도: {row['base_risk']:.3f}<br>"
                f"참조위험도: {row['ref_risk']:.3f}<br>"
                f"최종위험도: <b>{row['final_risk']:.3f}</b><br>"
                f"권고시설: {row['facility_rec']}"
            )
            folium.Marker(
                location=[row["cy"], row["cx"]],
                tooltip=tooltip_txt,
                popup=folium.Popup(popup_html, max_width=260),
                icon=folium.Icon(
                    color=style["color"],
                    icon=style["icon"],
                    prefix=style["prefix"],
                ),
            ).add_to(layer)

        layer.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)


def add_legend(m: folium.Map) -> None:
    """지도 우하단 고정 범례 추가."""
    items_html = "".join(
        f'<div style="display:flex;align-items:center;gap:6px;margin-bottom:4px;">'
        f'<div style="width:16px;height:16px;background:{color};border-radius:3px;flex-shrink:0;"></div>'
        f'<span>{label}</span></div>'
        for color, label in LEGEND_ITEMS
    )
    legend_html = f"""
    <div style="
        position: fixed;
        bottom: 30px; right: 10px; z-index: 1000;
        background: white; padding: 12px 14px;
        border-radius: 8px;
        box-shadow: 2px 2px 8px rgba(0,0,0,.25);
        font-size: 12px; line-height: 1.6;
        min-width: 150px;
    ">
        <b style="font-size:13px;">예측 위험도</b><br><br>
        {items_html}
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))
