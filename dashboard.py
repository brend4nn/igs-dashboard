import os

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API = os.getenv("IGS_API_URL", "http://127.0.0.1:8000").rstrip("/")
SCORES = ["Inclusion", "Growth", "Economy", "Community"]
COLUMNS = [f"{score.lower()}_score" for score in SCORES]
GROUPS = {
    "Low income": {"06037102107", "06065045117", "06059099251", "06001400300", "06073008339"},
    "High income": {"06085511712", "06075010200", "06041110100", "06013355102", "06059062610"},
}

st.set_page_config(page_title="California IGS Dashboard", layout="wide")
st.title("California IGS Dashboard")
st.caption("Inclusion, growth, economy and community across California census tracts.")
st.info("Lab sample data · tract-level scores only. Income groups are supplied by the handout.")

if "token" not in st.session_state:
    if st.session_state.pop("expired", False):
        st.warning("Your session expired. Please sign in again.")
    with st.sidebar.form("login", clear_on_submit=True):
        st.header("Sign in")
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        try:
            response = requests.post(f"{API}/token", data={"username": username, "password": password}, timeout=8)
            if response.status_code == 401:
                st.error("Incorrect username or password.")
            else:
                response.raise_for_status()
                st.session_state.token = response.json()["access_token"]
                st.rerun()
        except requests.RequestException:
            st.error("The API could not complete sign-in. Check that FastAPI is running.")
    st.stop()

if st.sidebar.button("Sign out"):
    del st.session_state.token
    st.rerun()

try:
    response = requests.get(f"{API}/tracts/", headers={"Authorization": f"Bearer {st.session_state.token}"}, timeout=8)
    if response.status_code == 401:
        del st.session_state.token
        st.session_state.expired = True
        st.rerun()
    response.raise_for_status()
except requests.RequestException:
    st.error("Unable to retrieve census tract data. Check that FastAPI is running.")
    st.stop()

data = pd.DataFrame(response.json(), columns=["census_tract", *COLUMNS])
tracts = sorted(data["census_tract"].unique())
st.sidebar.header("Filters")
selected = st.sidebar.selectbox("Census tract", ["All", *tracts])
minimum = st.sidebar.slider("Minimum Inclusion score", 0, 100, 0)

filtered = data[data["inclusion_score"] >= minimum]
if selected != "All":
    filtered = filtered[filtered["census_tract"] == selected]

st.caption(f"Showing {len(filtered)} of {len(data)} census tracts")
table, scatter = st.columns(2)
with table:
    st.subheader("Census tract data")
    st.dataframe(filtered.rename(columns=dict(zip(["census_tract", *COLUMNS], ["Tract ID", *SCORES]))),
                 hide_index=True)
with scatter:
    st.subheader("Inclusion vs. Growth")
    if filtered.empty:
        st.info("No tracts match the current filters.")
    else:
        figure = px.scatter(filtered, x="inclusion_score", y="growth_score", color="census_tract",
                            labels={"inclusion_score": "Inclusion", "growth_score": "Growth", "census_tract": "Tract ID"},
                            range_x=[0, 100], range_y=[0, 100])
        st.plotly_chart(figure)

st.subheader("Average scores by income group")
st.caption("Calculated across the full dataset so both groups remain comparable when filters are active.")
records = data.to_dict("records")
averages = []
for group, ids in GROUPS.items():
    members = [row for row in records if row["census_tract"] in ids]
    if members:
        averages.extend({"Group": group, "Metric": label, "Average": sum(row[key] for row in members) / len(members)}
                        for label, key in zip(SCORES, COLUMNS))
if averages:
    st.plotly_chart(px.bar(pd.DataFrame(averages), x="Metric", y="Average", color="Group",
                          barmode="group", range_y=[0, 100]))
with st.expander("Methodology and data ethics"):
    st.write("The CSV contains hypothetical scores. The chart uses unweighted averages for the five assigned tracts "
             "in each income group. Tracts outside those groups are excluded from the comparison. "
             "Evaluate data coverage before using these metrics in funding or policy decisions.")
