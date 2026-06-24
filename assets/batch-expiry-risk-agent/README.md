# Batch Expiry Risk Agent

A proactive batch expiry risk management agent that scans SAP EWM batch records and SAP IBP demand forecasts to identify at-risk inventory, scores and prioritises batches, and recommends concrete actions to prevent write-offs.

## Overview

Uses A2A Protocol, LangGraph, LiteLLM, and SAP Cloud SDK.

## Structure

- `app/main.py` - A2A server entry
- `app/agent_executor.py` - Request handling
- `app/agent.py` - Agent logic
