"""서울시 음주사고 대시보드

실행 방법
    pip install streamlit pandas matplotlib seaborn openpyxl
    streamlit run app.py

같은 폴더에 seoul_accident.csv, seoul_accident_specific.xlsx 파일이 있어야 합니다.
"""

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import streamlit as st
from matplotlib import font_manager

st.set_page_config(page_title="서울시 음주사고 대시보드", layout="wide")

# 실행 환경에 있는 한글 폰트 자동 선택
installed = {f.name for f in font_manager.fontManager.ttflist}
for font in ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR"]:
    if font in installed:
        plt.rcParams["font.family"] = font
        break
plt.rcParams["axes.unicode_minus"] = False

DAYS = ["월", "화", "수", "목", "금", "토", "일"]
SLOTS = ["00~03", "04~07", "08~11", "12~15", "16~19", "20~23"]
TYPES = ["음주사고", "무면허사고", "뺑소니사고", "고속국도사고", "대형사고"]


@st.cache_data
def load_data():
    acc = pd.read_csv("seoul_accident.csv", dtype={"사고번호": "string"})
    special = pd.read_excel(
        "seoul_accident_specific.xlsx", sheet_name=None, dtype={"사고번호": "string"}
    )

    data = acc.copy()
    # 사고 1건당 1행을 유지하면서 특수사고 유형별 해당 여부 표시
    for name in TYPES:
        data[name] = data["사고번호"].isin(special[name]["사고번호"])

    time = pd.to_datetime(data["사고일시"], format="%Y년 %m월 %d일 %H시")
    data["연도"] = time.dt.year
    data["요일번호"] = time.dt.dayofweek
    data["시간대번호"] = time.dt.hour // 4
    data["자치구"] = data["시군구"].str.split().str[1]
    data.loc[data["자치구"] == "미분류", "자치구"] = None
    data["사망중상동반"] = (data["사망자수"] > 0) | (data["중상자수"] > 0)
    data["사고유형대분류"] = data["사고유형"].str.split(" - ").str[0]
    return data


try:
    data = load_data()
except FileNotFoundError:
    st.error("seoul_accident.csv와 seoul_accident_specific.xlsx를 app.py와 같은 폴더에 넣어 주세요.")
    st.stop()

# ---------------- 사이드바 필터 ----------------
st.sidebar.header("필터")
years = st.sidebar.multiselect("연도", [2019, 2020], default=[2019, 2020])
target = st.sidebar.selectbox("분석할 특수사고 유형", TYPES[:4])
gu_options = ["서울 전체"] + sorted(data["자치구"].dropna().unique())
gu = st.sidebar.selectbox("자치구", gu_options)

view = data[data["연도"].isin(years)]
if gu != "서울 전체":
    view = view[view["자치구"] == gu]

if view.empty:
    st.warning("선택한 조건에 해당하는 사고가 없습니다.")
    st.stop()

# ---------------- 핵심 지표 ----------------
st.title(f"서울시 {target} 대시보드")
st.caption("2019~2020년 서울시 교통사고 데이터 · 비중 = 해당 조건 전체 사고 중 선택한 유형의 사고 비율")

seoul_share = data[data["연도"].isin(years)][target].mean() * 100
share = view[target].mean() * 100
target_rows = view[view[target]]

c1, c2, c3, c4 = st.columns(4)
c1.metric("전체 사고", f"{len(view):,}건")
c2.metric(f"{target}", f"{len(target_rows):,}건")
c3.metric(f"{target} 비중", f"{share:.2f}%", f"{share - seoul_share:+.2f}%p (서울 대비)")
dawn = (target_rows["시간대번호"] == 0).mean() * 100 if len(target_rows) else 0
c4.metric("00~03시 발생 비율", f"{dawn:.1f}%")

# ---------------- 요일·시간대 히트맵 ----------------
left, right = st.columns(2)

with left:
    st.subheader("요일·시간대별 비중과 건수")
    grouped = view.groupby(["요일번호", "시간대번호"])[target].agg(["count", "sum"])
    rate = (grouped["sum"] / grouped["count"] * 100).unstack().reindex(index=range(7), columns=range(6))
    count = grouped["sum"].unstack().reindex(index=range(7), columns=range(6)).fillna(0)
    labels = rate.round(1).astype(str) + "%\n(" + count.astype(int).astype(str) + "건)"

    fig, ax = plt.subplots(figsize=(7, 4.5))
    sns.heatmap(rate, cmap="Blues", annot=labels, fmt="", annot_kws={"fontsize": 7},
                cbar_kws={"label": "비중 (%)"}, ax=ax)
    ax.set_xticklabels(SLOTS, rotation=0)
    ax.set_yticklabels(DAYS, rotation=0)
    ax.set_xlabel("시간대")
    ax.set_ylabel("요일")
    st.pyplot(fig)
    st.caption("건수가 적은 칸의 높은 비중은 과도하게 해석하지 않도록 주의하세요.")

# ---------------- 자치구 비교 ----------------
with right:
    st.subheader("자치구별 사고 규모와 비중")
    by_gu = (
        data[data["연도"].isin(years)].dropna(subset=["자치구"])
        .groupby("자치구")[target].agg(["count", "sum"])
    )
    by_gu["비중"] = by_gu["sum"] / by_gu["count"] * 100

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.scatter(by_gu["count"], by_gu["비중"], color="steelblue")
    if gu != "서울 전체":
        ax.scatter(by_gu.loc[gu, "count"], by_gu.loc[gu, "비중"], color="darkorange", s=120, zorder=3)
    for name, row in by_gu.iterrows():
        ax.annotate(name, (row["count"], row["비중"]), fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.axvline(by_gu["count"].mean(), color="gray", linestyle="--")
    ax.axhline(seoul_share, color="gray", linestyle="--")
    ax.set_xlabel("전체 사고 건수 (건)")
    ax.set_ylabel(f"{target} 비중 (%)")
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    st.pyplot(fig)
    st.caption("점선: 자치구 평균 사고 건수 / 서울 전체 비중. 오른쪽 위 영역이 우선 검토 후보입니다.")

# ---------------- 심각도: 사고유형별 층화 비교 ----------------
st.subheader("사망·중상 동반 사고 비율: 사고유형을 맞춰 비교하기")
label = view[target].map({True: target, False: "그 외 사고"})
strat = (
    view.groupby(["사고유형대분류", label])["사망중상동반"].mean().mul(100).unstack()
    .reindex(index=["차대사람", "차대차", "차량단독"], columns=["그 외 사고", target])
)
overall = view.groupby(label)["사망중상동반"].mean().mul(100).reindex(["그 외 사고", target])

c5, c6 = st.columns([1, 2])
with c5:
    st.write("**전체 비교**")
    st.dataframe(overall.round(2).rename("사망·중상 동반 비율(%)"))
with c6:
    st.write("**사고유형별 비교**")
    st.bar_chart(strat.round(2))
st.caption("전체 비교와 사고유형별 비교의 결과가 다를 수 있습니다. 집단마다 사고유형 구성이 다르기 때문입니다(심슨의 역설).")
