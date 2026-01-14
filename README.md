# MCP Flight Search Demo

A flight search application demonstrating the Model Context Protocol (MCP) pattern, using FastMCP server and FastAPI client with Gemini AI for natural language query processing.

## Overview

This project implements a flight search system with two main components:

* **MCP Server** (`server.py`): Handles flight search operations using the FastMCP framework
* **FastAPI Client** (`main.py`): Provides a REST API that processes natural language queries using Google's Gemini AI and communicates with the MCP server

## Prerequisites

* Python 3.8+
* Google Gemini API key
* Mock flight API endpoint

## Installation

1. Clone the repository:

```bash
git clone <your-repo-url>
cd MCP-Demo
```

2. Create a virtual environment:

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Create a `.env` file in the root directory:

```env
GEMINI_API_KEY=your_gemini_api_key_here
MODEL_NAME=gemini-1.5-flash
MOCK_API_URL=your_mock_api_url_here
API_PORT=8000
```

## Running the MCP Server

The MCP server runs automatically when called by the FastAPI client. To test it standalone:

```bash
python server.py
```

### Running the FastAPI Application

```bash
python main.py #using uvicorn -> uvicorn main:app --reload
```

The API will be available at `http://localhost:8000`

## Project Structure

```
MCP-Demo/
├── main.py              # FastAPI application with Gemini integration
├── server.py            # FastMCP server with flight search tool
├── requirements.txt     # Python dependencies
├── pyproject.toml       # Project configuration
├── .env                 # Environment variables (not in repo)
├── .gitignore          # Git ignore rules
├── README.md           # This file
└── venv/               # Virtual environment (not in repo)
```
