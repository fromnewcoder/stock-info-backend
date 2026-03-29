#!/usr/bin/env python3
"""SSE Data Backend API - Serves SSE stock data from SQLite"""

import sqlite3
import json
from datetime import datetime
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

app = FastAPI(title="SSE Data API")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "/root/.openclaw/workspace/sse-backend/sse_data.db"


def row_to_dict(row, cols):
    return dict(zip(cols, row))


@app.get("/")
def root():
    return {"message": "SSE Data API", "endpoints": ["/stats", "/trading", "/dates"]}


@app.get("/dates")
def get_available_dates():
    """Get list of available trading dates"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT trade_date FROM stock_statistics ORDER BY trade_date DESC")
    dates = [row[0] for row in cur.fetchall()]
    conn.close()
    return {"dates": dates}


@app.get("/stats")
def get_stats(
    date: str = Query(None, description="Trade date in YYYYMMDD format"),
    product: str = Query(None, description="Product name: 股票, 主板, 科创板")
):
    """Get stock statistics, optionally filtered by date and product"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    query = "SELECT * FROM stock_statistics WHERE 1=1"
    params = []
    
    if date:
        query += " AND trade_date = ?"
        params.append(date)
    
    if product:
        query += " AND product_name = ?"
        params.append(product)
    
    query += " ORDER BY trade_date DESC, product_name"
    
    cur.execute(query, params)
    rows = [dict(row) for row in cur.fetchall()]
    conn.close()
    
    return {"data": rows, "count": len(rows)}


@app.get("/trading")
def get_trading(
    date: str = Query(None, description="Trade date in YYYYMMDD format"),
    product_code: str = Query(None, description="Product code: 01, 02, 03, 17")
):
    """Get daily trading data, optionally filtered"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    query = "SELECT * FROM daily_trading WHERE 1=1"
    params = []
    
    if date:
        query += " AND trade_date = ?"
        params.append(date)
    
    if product_code:
        query += " AND product_code = ?"
        params.append(product_code)
    
    query += " ORDER BY trade_date DESC, product_code"
    
    cur.execute(query, params)
    rows = [dict(row) for row in cur.fetchall()]
    conn.close()
    
    return {"data": rows, "count": len(rows)}


@app.get("/summary")
def get_summary(date: str = Query(None, description="Trade date in YYYYMMDD format")):
    """Get combined summary for a date (or latest if no date provided)"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    if not date:
        cur.execute("SELECT trade_date FROM stock_statistics ORDER BY trade_date DESC LIMIT 1")
        row = cur.fetchone()
        date = row[0] if row else None
    
    if not date:
        return {"error": "No data available"}
    
    cur.execute("SELECT * FROM stock_statistics WHERE trade_date = ?", (date,))
    stats = [dict(row) for row in cur.fetchall()]
    
    cur.execute("SELECT * FROM daily_trading WHERE trade_date = ?", (date,))
    trading = [dict(row) for row in cur.fetchall()]
    
    conn.close()
    
    return {
        "date": date,
        "statistics": stats,
        "trading": trading
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
