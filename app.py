import sys
import os

# utils 패키지 경로 추가
sys.path.insert(0, os.path.dirname(__file__))

import geopandas as gpd
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from utils.map_utils import add_facility_markers, add_legend, make_choropleth

# ──────────────────────────────────────────────
# 페이지 설정
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="하남교산 스마트 시설물 시뮬레이터",
    page_icon="🗺️",
    layout="wide",
)

DATA_PATH = os.path.join(os.path.dirname(__file__), "data", "hanam_risk.geojson")

ALL_FACILITIES = ["CCTV(고우선)", "CCTV", "횡단보도", "과속방지턱", "스쿨존지정"]


@st.cache_data
def load_data() -> gpd.GeoDataFrame:
    gdf = gpd.read_file(DATA_PATH)
    gdf["base_risk"] = gdf["base_risk"].astype(float)
    gdf["ref_risk"] = gdf["ref_risk"].astype(float)
    gdf["final_risk"] = gdf["final_risk"].astype(float)
    gdf["facility_rec"] = gdf["facility_rec"].fillna("-")
    return gdf


# ──────────────────────────────────────────────
# 헤더
# ──────────────────────────────────────────────
st.title("하남교산 스마트 시설물 인터랙티브 시뮬레이터")
st.caption("3기 신도시 하남교산 — blockType 기반 예측 위험도 및 시설물 권고 결과 탐색")

gdf_all = load_data()

# ──────────────────────────────────────────────
# 사이드바
# ──────────────────────────────────────────────
with st.sidebar:
    st.header("필터 설정")

    # 위험도 슬라이더
    st.subheader("위험도 필터")
    min_risk = st.slider(
        "최소 위험도 (하한)",
        min_value=0.0,
        max_value=1.0,
        value=0.0,
        step=0.01,
        format="%.2f",
    )

    # 토지이용 유형
    st.subheader("토지이용 유형")
    all_block_types = sorted(gdf_all["blockType"].dropna().unique().tolist())
    selected_types = st.multiselect(
        "blockType 선택 (기본: 전체)",
        options=all_block_types,
        default=all_block_types,
    )

    # 시설물 레이어
    st.subheader("시설물 레이어")
    selected_facilities: list[str] = []
    for fac in ALL_FACILITIES:
        if st.checkbox(fac, value=True, key=f"fac_{fac}"):
            selected_facilities.append(fac)

    # 지도 타일
    st.subheader("지도 타일")
    tile_choice = st.radio(
        "",
        options=["CartoDB positron", "OpenStreetMap"],
        index=0,
    )

# ──────────────────────────────────────────────
# 데이터 필터링
# ──────────────────────────────────────────────
if not selected_types:
    st.warning("토지이용 유형을 하나 이상 선택하세요.")
    st.stop()

filtered = gdf_all[
    (gdf_all["final_risk"] >= min_risk)
    & (gdf_all["blockType"].isin(selected_types))
].copy()

if filtered.empty:
    st.warning("필터 조건에 맞는 격자가 없습니다. 조건을 완화해 주세요.")
    st.stop()

# 필터 후 분위수 동적 재계산
q50 = filtered["final_risk"].quantile(0.50)
q75 = filtered["final_risk"].quantile(0.75)

# ──────────────────────────────────────────────
# 통계 카드
# ──────────────────────────────────────────────
total_cnt = len(filtered)
fac_cnt = (filtered["facility_rec"] != "-").sum()
high_cnt = (filtered["final_risk"] >= q75).sum()
avg_risk = filtered["final_risk"].mean()

col1, col2, col3, col4 = st.columns(4)
col1.metric("총 격자 수", f"{total_cnt:,}개")
col2.metric("시설물 권고 격자", f"{fac_cnt:,}개")
col3.metric("고위험 격자 (상위 25%)", f"{high_cnt:,}개")
col4.metric("평균 위험도", f"{avg_risk:.3f}")

st.divider()

# ──────────────────────────────────────────────
# 지도
# ──────────────────────────────────────────────
map_obj = make_choropleth(filtered, q50, q75, tile_choice)

if selected_facilities:
    add_facility_markers(map_obj, filtered, selected_facilities)

add_legend(map_obj)

st_folium(map_obj, width=None, height=620, returned_objects=[])

# ──────────────────────────────────────────────
# 분위수 정보
# ──────────────────────────────────────────────
st.caption(
    f"현재 필터 기준 분위수 — 중위값 (q50): **{q50:.3f}** / 상위 25% (q75): **{q75:.3f}**"
)

# ──────────────────────────────────────────────
# 상세 테이블
# ──────────────────────────────────────────────
with st.expander("상세 데이터 테이블 (최종위험도 상위 50개)", expanded=False):
    top50 = (
        filtered[["gid", "blockType", "base_risk", "ref_risk", "final_risk", "facility_rec"]]
        .nlargest(50, "final_risk")
        .rename(
            columns={
                "gid": "격자ID",
                "blockType": "토지이용",
                "base_risk": "기본위험도",
                "ref_risk": "참조위험도",
                "final_risk": "최종위험도",
                "facility_rec": "권고시설물",
            }
        )
        .reset_index(drop=True)
    )

    def highlight_risk(val):
        if isinstance(val, float):
            if val >= q75:
                return "background-color: #FFCDD2"
            elif val >= q50:
                return "background-color: #FFE0B2"
            elif val >= q50 * 0.9:
                return "background-color: #FFF9C4"
        return ""

    styled = top50.style.applymap(highlight_risk, subset=["최종위험도"])
    st.dataframe(styled, use_container_width=True, height=400)

# ──────────────────────────────────────────────
# 시설물별 권고 집계
# ──────────────────────────────────────────────
with st.expander("시설물 유형별 권고 집계", expanded=False):
    from collections import Counter

    rec_rows = filtered[filtered["facility_rec"] != "-"]["facility_rec"]
    all_recs: list[str] = []
    for r in rec_rows:
        all_recs.extend([x.strip() for x in r.split(",")])

    counts = Counter(all_recs)
    if counts:
        df_fac = (
            pd.DataFrame(counts.items(), columns=["시설물", "권고 격자 수"])
            .sort_values("권고 격자 수", ascending=False)
            .reset_index(drop=True)
        )
        st.bar_chart(df_fac.set_index("시설물"))
        st.dataframe(df_fac, use_container_width=True)
    else:
        st.info("현재 필터 조건에서 권고 시설물이 없습니다.")
