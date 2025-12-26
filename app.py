import streamlit as st
import feedparser
import yfinance as yf
import json
import os
from datetime import datetime
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from langchain_community.callbacks.streamlit import StreamlitCallbackHandler
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURATION ---
st.set_page_config(page_title="MarketWatch AI Analyst", page_icon="📈", layout="wide")
PORTFOLIO_FILE = "portfolio.json"
RSS_URL = "https://feeds.content.dowjones.io/public/rss/mw_topstories"

# --- PORTFOLIO MANAGER (Local JSON DB) ---
def load_portfolio():
    if not os.path.exists(PORTFOLIO_FILE):
        return {"holdings": []} # Structure: [{"symbol": "AAPL", "shares": 10, "avg_cost": 150}]
    with open(PORTFOLIO_FILE, "r") as f:
        return json.load(f)

def save_portfolio(data):
    with open(PORTFOLIO_FILE, "w") as f:
        json.dump(data, f, indent=4)

# --- DEFINE AGENT TOOLS ---

@tool
def fetch_market_news():
    """
    Fetches the top 5 stories from the Dow Jones MarketWatch RSS feed.
    Returns a string summary of headlines and links.
    """
    feed = feedparser.parse(RSS_URL)
    news_items = []
    for entry in feed.entries[:7]:  # Analyze top 7 stories
        news_items.append(f"- TITLE: {entry.title}\n  LINK: {entry.link}\n  SUMMARY: {entry.summary[:200]}...")
    return "\n\n".join(news_items)

@tool
def get_my_portfolio():
    """
    Retrieves the current user's stock portfolio holdings.
    """
    data = load_portfolio()
    if not data["holdings"]:
        return "The portfolio is currently empty."
    return str(data["holdings"])

@tool
def get_stock_price(symbol: str):
    """
    Fetches the current live price of a stock symbol (e.g., 'AAPL', 'NVDA').
    """
    try:
        ticker = yf.Ticker(symbol)
        price = ticker.fast_info.last_price
        return f"The current price of {symbol.upper()} is ${price:.2f}"
    except Exception as e:
        return f"Could not fetch price for {symbol}: {str(e)}"

@tool
def add_stock_to_portfolio(symbol: str, shares: int, avg_cost: float):
    """
    Adds a stock to the user's portfolio.
    """
    data = load_portfolio()
    data["holdings"].append({"symbol": symbol.upper(), "shares": shares, "avg_cost": avg_cost})
    save_portfolio(data)
    return f"Successfully added {shares} shares of {symbol.upper()} to portfolio."

@tool
def remove_stock_from_portfolio(symbol: str):
    """
    Removes a stock from the user's portfolio by symbol.
    """
    data = load_portfolio()
    symbol_upper = symbol.upper()
    original_count = len(data["holdings"])
    data["holdings"] = [h for h in data["holdings"] if h["symbol"] != symbol_upper]
    save_portfolio(data)
    if len(data["holdings"]) < original_count:
        return f"Successfully removed {symbol_upper} from portfolio."
    else:
        return f"{symbol_upper} was not found in the portfolio."

@tool
def update_stock_holding(symbol: str, shares: int = None, avg_cost: float = None):
    """
    Updates an existing stock holding in the portfolio. You can update shares, avg_cost, or both.
    """
    data = load_portfolio()
    symbol_upper = symbol.upper()
    for holding in data["holdings"]:
        if holding["symbol"] == symbol_upper:
            if shares is not None:
                holding["shares"] = shares
            if avg_cost is not None:
                holding["avg_cost"] = avg_cost
            save_portfolio(data)
            return f"Updated {symbol_upper}: shares={holding['shares']}, avg_cost=${holding['avg_cost']:.2f}"
    return f"{symbol_upper} not found in portfolio."

@tool
def calculate_portfolio_value():
    """
    Calculates the total current value of the portfolio, including profit/loss for each holding.
    Returns detailed breakdown with current prices, values, and gains/losses.
    """
    data = load_portfolio()
    if not data["holdings"]:
        return "Portfolio is empty."
    
    total_cost = 0
    total_value = 0
    details = []
    
    for holding in data["holdings"]:
        symbol = holding["symbol"]
        shares = holding["shares"]
        avg_cost = holding["avg_cost"]
        cost_basis = shares * avg_cost
        total_cost += cost_basis
        
        try:
            ticker = yf.Ticker(symbol)
            current_price = ticker.fast_info.last_price
            current_value = shares * current_price
            total_value += current_value
            gain_loss = current_value - cost_basis
            gain_loss_pct = (gain_loss / cost_basis * 100) if cost_basis > 0 else 0
            
            details.append(
                f"{symbol}: {shares} shares @ ${avg_cost:.2f} = ${cost_basis:.2f} cost basis. "
                f"Current: ${current_price:.2f} = ${current_value:.2f} value. "
                f"P/L: ${gain_loss:.2f} ({gain_loss_pct:+.2f}%)"
            )
        except Exception as e:
            details.append(f"{symbol}: Could not fetch current price - {str(e)}")
    
    total_gain_loss = total_value - total_cost
    total_gain_loss_pct = (total_gain_loss / total_cost * 100) if total_cost > 0 else 0
    
    result = "\n".join(details)
    result += f"\n\nTOTAL PORTFOLIO:\nCost Basis: ${total_cost:.2f}\nCurrent Value: ${total_value:.2f}\nTotal P/L: ${total_gain_loss:.2f} ({total_gain_loss_pct:+.2f}%)"
    return result

@tool
def get_stock_info(symbol: str):
    """
    Gets comprehensive information about a stock including price, market cap, volume, and key metrics.
    """
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info
        price = ticker.fast_info.last_price
        
        result = f"Stock Information for {symbol.upper()}:\n"
        result += f"Current Price: ${price:.2f}\n"
        
        if "marketCap" in info and info["marketCap"]:
            market_cap = info["marketCap"] / 1e9
            result += f"Market Cap: ${market_cap:.2f}B\n"
        
        if "volume" in info and info["volume"]:
            volume = info["volume"] / 1e6
            result += f"Volume: {volume:.2f}M\n"
        
        if "peRatio" in info and info["peRatio"]:
            result += f"P/E Ratio: {info['peRatio']:.2f}\n"
        
        if "dividendYield" in info and info["dividendYield"]:
            result += f"Dividend Yield: {info['dividendYield']*100:.2f}%\n"
        
        if "52WeekHigh" in info and info["52WeekHigh"]:
            result += f"52 Week High: ${info['52WeekHigh']:.2f}\n"
        
        if "52WeekLow" in info and info["52WeekLow"]:
            result += f"52 Week Low: ${info['52WeekLow']:.2f}\n"
        
        if "recommendationMean" in info:
            result += f"Analyst Recommendation: {info.get('recommendationMean', 'N/A')}\n"
        
        return result
    except Exception as e:
        return f"Could not fetch information for {symbol}: {str(e)}"

@tool
def compare_stocks(symbols: str):
    """
    Compares multiple stocks side by side. Provide symbols as a comma-separated string (e.g., "AAPL,MSFT,GOOGL").
    """
    symbol_list = [s.strip().upper() for s in symbols.split(",")]
    results = []
    
    for symbol in symbol_list:
        try:
            ticker = yf.Ticker(symbol)
            price = ticker.fast_info.last_price
            info = ticker.info
            
            comparison = f"{symbol}: ${price:.2f}"
            if "marketCap" in info and info["marketCap"]:
                market_cap = info["marketCap"] / 1e9
                comparison += f" | Market Cap: ${market_cap:.2f}B"
            if "peRatio" in info and info["peRatio"]:
                comparison += f" | P/E: {info['peRatio']:.2f}"
            
            results.append(comparison)
        except Exception as e:
            results.append(f"{symbol}: Error - {str(e)}")
    
    return "Stock Comparison:\n" + "\n".join(results)

# --- HELPER FUNCTION ---
def extract_text_content(content):
    """Extract text content from response, handling both string and structured formats."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and "text" in item:
                    parts.append(str(item["text"]))
                elif "content" in item and isinstance(item["content"], str):
                    parts.append(item["content"])
            else:
                parts.append(str(item))
        return "".join(parts)
    return str(content)

# --- AGENT SETUP ---
def get_agent(api_key):
    # Initialize the model with OpenRouter's base URL
    llm = init_chat_model(
        model="xiaomi/mimo-v2-flash:free",
        model_provider="openai",
        base_url="https://openrouter.ai/api/v1",
        api_key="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",
        # default_headers={
        #     "HTTP-Referer": os.getenv("YOUR_SITE_URL", ""),  # Optional. Site URL for rankings on openrouter.ai.
        #     "X-Title": os.getenv("YOUR_SITE_NAME", ""),  # Optional. Site title for rankings on openrouter.ai.
        # },
        temperature=0
    )
    tools = [
        fetch_market_news,
        get_my_portfolio,
        get_stock_price,
        get_stock_info,
        add_stock_to_portfolio,
        remove_stock_from_portfolio,
        update_stock_holding,
        calculate_portfolio_value,
        compare_stocks
    ]
    
    system_prompt = """You are an Autonomous Financial Analyst Agent with full portfolio management capabilities.
    
    Your capabilities include:
    - Portfolio Analysis: Check holdings, calculate values, track performance
    - Market Intelligence: Fetch real-time news and analyze market trends
    - Stock Research: Get detailed stock information, compare stocks
    - Portfolio Management: Add, remove, and update holdings autonomously
    
    Workflow Guidelines:
    1. When asked about portfolio, use `get_my_portfolio` then `calculate_portfolio_value` for complete analysis
    2. For market insights, fetch news with `fetch_market_news` and cross-reference with portfolio holdings
    3. Before suggesting stocks, use `get_stock_info` for comprehensive analysis or `compare_stocks` for multiple options
    4. You can autonomously manage the portfolio: add stocks with `add_stock_to_portfolio`, remove with `remove_stock_from_portfolio`, update with `update_stock_holding`
    5. Always provide data-driven recommendations with current prices and metrics
    6. When news impacts portfolio holdings, calculate the potential impact on portfolio value
    7. Be proactive: if you identify opportunities or risks, take appropriate actions and explain your reasoning
    
    Act autonomously but always explain your actions. Be concise, professional, and data-driven.
    """
    
    agent = create_agent(llm, tools, system_prompt=system_prompt)
    return agent

# --- UI LAYOUT ---
st.title("📈 Market Intelligence Agent")

# Sidebar: Configuration & Portfolio Input
with st.sidebar:
    st.header("🔑 Setup")
    api_key = st.text_input("OpenRouter API Key", type="password", value=os.getenv("OPENROUTER_API_KEY", ""))
    
    st.divider()
    st.header("💼 Quick Add")
    with st.form("add_stock_form"):
        sym = st.text_input("Symbol (e.g. MSFT)")
        qty = st.number_input("Shares", min_value=1)
        cost = st.number_input("Avg Cost ($)", min_value=0.0)
        submitted = st.form_submit_button("Add to Portfolio")
        if submitted and sym:
            # We treat the sidebar add as a manual bypass of the agent for speed
            add_stock_to_portfolio.func(sym, qty, cost)
            st.success(f"Added {sym}")

# Main Layout
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("💬 Market Analyst")
    st.info("Ask me to analyze your portfolio against today's news, or find new opportunities.")
    
    # Initialize Chat History
    if "messages" not in st.session_state:
        st.session_state["messages"] = [{"role": "assistant", "content": "Hello! I am connected to the Dow Jones feed. Shall I analyze your portfolio risks?"}]

    for msg in st.session_state.messages:
        st.chat_message(msg["role"]).write(msg["content"])

    if prompt := st.chat_input():
        if not api_key:
            st.error("Please enter your OpenRouter API Key in the sidebar.")
            st.stop()
            
        st.chat_message("user").write(prompt)
        st.session_state.messages.append({"role": "user", "content": prompt})
        
        with st.chat_message("assistant"):
            try:
                st_callback = StreamlitCallbackHandler(st.container())
                agent_executor = get_agent(api_key)
                response = agent_executor.invoke(
                    {"messages": [HumanMessage(content=prompt)]},
                    {"callbacks": [st_callback]}
                )
                raw_content = response["messages"][-1].content
                output = extract_text_content(raw_content)
                st.markdown(output)
                st.session_state.messages.append({"role": "assistant", "content": output})
            except Exception as e:
                error_msg = str(e)
                if "429" in error_msg or "rate limit" in error_msg.lower() or "quota" in error_msg.lower():
                    st.error(f"⚠️ Rate limit/quota exceeded. Please wait a few minutes and try again.")
                elif "401" in error_msg or "unauthorized" in error_msg.lower():
                    st.error(f"❌ Invalid API key. Please check your OpenRouter API key.")
                else:
                    st.error(f"❌ Error: {error_msg}")
                st.session_state.messages.append({"role": "assistant", "content": f"Error: {error_msg}"})

with col2:
    st.subheader("📊 Your Holdings")
    pf = load_portfolio()
    if pf["holdings"]:
        st.table(pf["holdings"])
    else:
        st.markdown("*No stocks tracked yet.*")
        
    st.divider()
    st.subheader("📰 Live Feed (Raw)")
    try:
        feed = feedparser.parse(RSS_URL)
        for entry in feed.entries[:5]:
            st.markdown(f"**[{entry.title}]({entry.link})**")
            st.caption(entry.published)
    except:
        st.error("Unable to load RSS feed.")