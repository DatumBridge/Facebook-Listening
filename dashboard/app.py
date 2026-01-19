import streamlit as st
import pandas as pd
import asyncio
from datetime import datetime
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import get_database

st.set_page_config(page_title="Social Listening Dashboard", layout="wide")

st.title("📊 Social Listening Dashboard")

# Function to fetching data from MongoDB
async def fetch_data():
    db = await get_database()
    collection = db["posts"]
    cursor = collection.find().sort("crawled_at", -1).limit(500)
    posts = await cursor.to_list(length=500)
    return posts

# Load data
try:
    posts = asyncio.run(fetch_data())
except Exception as e:
    st.error(f"Error connecting to database: {e}")
    posts = []

if not posts:
    st.warning("No data found in database. Use the Agent to crawl and analyze data first.")
    st.stop()

# Process data for visualization
data = []
for p in posts:
    analysis = p.get("analysis", {}) or {}
    data.append({
        "source": p.get("source"),
        "sentiment": analysis.get("sentiment", "unknown"),
        "sentiment_score": analysis.get("sentiment_score", 0),
        "topics": analysis.get("topics", []),
        "intent": analysis.get("intent", "unknown"),
        "crawled_at": p.get("crawled_at"),
        "content": p.get("content", "")[:100] + "..."
    })

df = pd.DataFrame(data)

# KPI Metrics
col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total Posts", len(df))
with col2:
    positive_pct = len(df[df['sentiment'] == 'positive']) / len(df) * 100 if len(df) > 0 else 0
    st.metric("Positive Sentiment", f"{positive_pct:.1f}%")
with col3:
    negative_pct = len(df[df['sentiment'] == 'negative']) / len(df) * 100 if len(df) > 0 else 0
    st.metric("Negative Sentiment", f"{negative_pct:.1f}%")

# Charts
st.subheader("Sentiment Analysis")
c1, c2 = st.columns(2)

with c1:
    st.write("Sentiment Distribution")
    st.bar_chart(df['sentiment'].value_counts())

with c2:
    st.write("Intent Distribution")
    st.bar_chart(df['intent'].value_counts())

# Topic Word Cloud (Simple List)
st.subheader("Trending Topics")
all_topics = []
for topics in df['topics']:
    if isinstance(topics, list):
        all_topics.extend(topics)
    elif isinstance(topics, str):
        all_topics.append(topics)

topic_counts = pd.Series(all_topics).value_counts().head(20)
st.bar_chart(topic_counts)

# Data Table
st.subheader("Recent Posts")
st.dataframe(df)

# Sidebar
st.sidebar.header("About")
st.sidebar.info("This dashboard visualizes data collected by the Social Listening Agent.")
if st.sidebar.button("Refresh Data"):
    st.rerun()
