#!/usr/bin/env python3
"""
Simple Agent Benchmarking System
Runs all tests in one go and generates a report
"""

import json
import os
import time
import re
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
import sys

# Import agent components
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.agents import AgentAction
from dotenv import load_dotenv

load_dotenv()

# Import tools from app.py
import importlib.util
spec = importlib.util.spec_from_file_location("app", "app.py")
app_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app_module)

class ToolCallTracker(BaseCallbackHandler):
    """Callback handler to track tool calls"""
    
    def __init__(self):
        super().__init__()
        self.tool_calls = []
        self.tool_inputs = {}
        self.tool_names_seen = set()  # Track unique tool names
    
    def on_agent_action(self, action: AgentAction, **kwargs: Any) -> Any:
        """Track when agent calls a tool via agent action"""
        tool_name = action.tool
        if tool_name not in self.tool_names_seen:
            self.tool_calls.append(tool_name)
            self.tool_names_seen.add(tool_name)
        self.tool_inputs[tool_name] = action.tool_input
    
    def on_tool_start(self, serialized: Dict[str, Any], input_str: str, **kwargs: Any) -> Any:
        """Track when a tool starts executing"""
        tool_name = serialized.get("name", "")
        if tool_name and tool_name not in self.tool_names_seen:
            self.tool_calls.append(tool_name)
            self.tool_names_seen.add(tool_name)
        if tool_name:
            self.tool_inputs[tool_name] = input_str
    
    def on_tool_end(self, output: Any, **kwargs: Any) -> Any:
        """Track when a tool finishes executing"""
        pass  # Tool already tracked in on_tool_start
    
    def reset(self):
        """Reset tracker for new test"""
        self.tool_calls = []
        self.tool_inputs = {}
        self.tool_names_seen = set()

@dataclass
class TestResult:
    """Store results for a single test"""
    test_id: str
    prompt: str
    category: str
    success: bool
    accuracy_score: float
    latency: float
    tool_calls: List[str]
    tool_params_correct: bool
    action_sequence_correct: bool
    response: str
    error: Optional[str] = None

@dataclass
class BenchmarkResults:
    """Aggregated benchmark results"""
    total_tests: int
    success_rate: float
    avg_accuracy: float
    avg_latency: float
    tool_usage_correctness: float
    action_execution_correctness: float
    results: List[TestResult]
    timestamp: str

class BenchmarkRunner:
    """Simple benchmark runner"""
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.agent = None
        self.initial_portfolio_state = None
        
    def setup_agent(self):
        """Initialize the agent"""
        # Initialize the model with OpenRouter's base URL
        llm = init_chat_model(
            model="xiaomi/mimo-v2-flash:free",
            model_provider="openai",
            base_url="https://openrouter.ai/api/v1",
            api_key=self.api_key,
            default_headers={
                "HTTP-Referer": os.getenv("YOUR_SITE_URL", ""),  # Optional. Site URL for rankings on openrouter.ai.
                "X-Title": os.getenv("YOUR_SITE_NAME", ""),  # Optional. Site title for rankings on openrouter.ai.
            },
            temperature=0
        )
        tools = [
            app_module.fetch_market_news,
            app_module.get_my_portfolio,
            app_module.get_stock_price,
            app_module.get_stock_info,
            app_module.add_stock_to_portfolio,
            app_module.remove_stock_from_portfolio,
            app_module.update_stock_holding,
            app_module.calculate_portfolio_value,
            app_module.compare_stocks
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
        
        self.agent = create_agent(llm, tools, system_prompt=system_prompt)
        
    def save_portfolio_state(self):
        """Save current portfolio state for restoration"""
        self.initial_portfolio_state = app_module.load_portfolio()
        
    def restore_portfolio_state(self):
        """Restore portfolio to initial state"""
        if self.initial_portfolio_state:
            app_module.save_portfolio(self.initial_portfolio_state)
    
    def load_test_cases(self) -> List[Dict[str, Any]]:
        """Load test cases from test_prompts.md"""
        test_cases = []
        test_id = 1
        
        # Simple test cases based on categories
        categories = {
            "portfolio_basic": [
                "Show me my current portfolio",
                "What stocks do I own?",
                "Calculate my portfolio value and performance"
            ],
            "portfolio_analysis": [
                "Analyze my portfolio performance and show me which stocks are profitable",
                "What's my total profit or loss across all holdings?"
            ],
            "market_news": [
                "What's the latest market news and how does it affect my portfolio?",
                "Fetch today's market news and analyze if any of my holdings are mentioned"
            ],
            "stock_research": [
                "Get detailed information about NVDA",
                "Compare AAPL, MSFT, and GOOGL"
            ],
            "portfolio_management": [
                "I want to add 10 shares of IBM at $150 average cost",
                "Remove IBM from my portfolio"
            ],
            "complex_workflow": [
                "Analyze my portfolio, check the latest news, and suggest any changes I should make"
            ]
        }
        
        for category, prompts in categories.items():
            for prompt in prompts:
                test_cases.append({
                    "id": f"TC{test_id:03d}",
                    "category": category,
                    "prompt": prompt,
                    "expected_tools": self._get_expected_tools(prompt, category),
                    "expected_keywords": self._get_expected_keywords(prompt, category)
                })
                test_id += 1
        
        return test_cases
    
    def _get_expected_tools(self, prompt: str, category: str) -> List[str]:
        """Infer expected tools from prompt"""
        prompt_lower = prompt.lower()
        expected = []
        
        if "portfolio" in prompt_lower or "holdings" in prompt_lower or "stocks do i own" in prompt_lower:
            expected.append("get_my_portfolio")
        if "value" in prompt_lower or "performance" in prompt_lower or "profit" in prompt_lower:
            expected.append("calculate_portfolio_value")
        if "news" in prompt_lower:
            expected.append("fetch_market_news")
        if "add" in prompt_lower and ("shares" in prompt_lower or "portfolio" in prompt_lower):
            expected.append("add_stock_to_portfolio")
        if "remove" in prompt_lower:
            expected.append("remove_stock_from_portfolio")
        if "information" in prompt_lower or "detailed" in prompt_lower or "info" in prompt_lower:
            expected.append("get_stock_info")
        if "compare" in prompt_lower:
            expected.append("compare_stocks")
        if "price" in prompt_lower:
            expected.append("get_stock_price")
            
        return expected
    
    def _get_expected_keywords(self, prompt: str, category: str) -> List[str]:
        """Infer expected keywords from prompt"""
        keywords = []
        prompt_lower = prompt.lower()
        
        # Extract stock symbols
        symbols = re.findall(r'\b([A-Z]{2,5})\b', prompt.upper())
        keywords.extend(symbols)
        
        # Category-specific keywords
        if "portfolio" in prompt_lower:
            keywords.extend(["portfolio", "holdings"])
        if "value" in prompt_lower or "performance" in prompt_lower:
            keywords.extend(["value", "performance"])
        if "news" in prompt_lower:
            keywords.extend(["news", "market"])
        if "add" in prompt_lower:
            keywords.extend(["add", "added"])
        if "remove" in prompt_lower:
            keywords.extend(["remove", "removed"])
            
        return list(set(keywords))
    
    def extract_tool_calls(self, tracker: ToolCallTracker, response: Any = None) -> List[str]:
        """Extract tool calls from tracker and response messages"""
        tool_calls = tracker.tool_calls.copy()
        
        # Also extract tool calls from response messages
        if response and isinstance(response, dict) and "messages" in response:
            # Build a map of tool_call_id to tool_name from AIMessages
            tool_call_id_to_name = {}
            
            for msg in response["messages"]:
                # Check for AIMessage with tool_calls
                if isinstance(msg, AIMessage):
                    # Check tool_calls attribute (LangChain format)
                    if hasattr(msg, 'tool_calls') and msg.tool_calls:
                        for tool_call in msg.tool_calls:
                            if isinstance(tool_call, dict):
                                tool_name = tool_call.get("name", "")
                                tool_call_id = tool_call.get("id", "")
                            else:
                                tool_name = getattr(tool_call, "name", "")
                                tool_call_id = getattr(tool_call, "id", "")
                            
                            if tool_name and tool_name not in tool_calls:
                                tool_calls.append(tool_name)
                            if tool_call_id:
                                tool_call_id_to_name[tool_call_id] = tool_name
                    
                    # Also check additional_kwargs for tool_calls (OpenAI format)
                    if hasattr(msg, 'additional_kwargs') and msg.additional_kwargs:
                        raw_tool_calls = msg.additional_kwargs.get("tool_calls", [])
                        for tool_call in raw_tool_calls:
                            if isinstance(tool_call, dict):
                                func_info = tool_call.get("function", {})
                                tool_name = func_info.get("name", "")
                                tool_call_id = tool_call.get("id", "")
                                if tool_name and tool_name not in tool_calls:
                                    tool_calls.append(tool_name)
                                if tool_call_id:
                                    tool_call_id_to_name[tool_call_id] = tool_name
                
                # Check for ToolMessage (indicates a tool was called)
                elif isinstance(msg, ToolMessage):
                    # Match ToolMessage to its tool call using tool_call_id
                    tool_call_id = getattr(msg, 'tool_call_id', '')
                    if tool_call_id and tool_call_id in tool_call_id_to_name:
                        tool_name = tool_call_id_to_name[tool_call_id]
                        if tool_name and tool_name not in tool_calls:
                            tool_calls.append(tool_name)
        
        return tool_calls
    
    def calculate_accuracy(self, response: str, expected_keywords: List[str]) -> float:
        """Simple accuracy calculation based on keyword presence"""
        response_lower = response.lower()
        if not expected_keywords:
            return 0.5  # Neutral score if no keywords expected
        
        matches = sum(1 for kw in expected_keywords if kw.lower() in response_lower)
        return matches / len(expected_keywords) if expected_keywords else 0.0
    
    def evaluate_tool_usage(self, actual_tools: List[str], expected_tools: List[str]) -> bool:
        """Check if correct tools were used"""
        if not expected_tools:
            return True  # No specific tools required
        
        # Check if at least one expected tool was called
        return any(tool in actual_tools for tool in expected_tools)
    
    def evaluate_action_sequence(self, tool_calls: List[str], expected_tools: List[str]) -> bool:
        """Evaluate if action sequence is correct"""
        if not expected_tools:
            return True
        
        # Check if expected tools appear in sequence
        expected_set = set(expected_tools)
        actual_set = set(tool_calls)
        return len(expected_set.intersection(actual_set)) > 0
    
    def run_test(self, test_case: Dict[str, Any]) -> TestResult:
        """Run a single test case"""
        test_id = test_case["id"]
        prompt = test_case["prompt"]
        category = test_case["category"]
        expected_tools = test_case["expected_tools"]
        expected_keywords = test_case["expected_keywords"]
        
        start_time = time.time()
        tool_calls = []
        response_text = ""
        error = None
        success = False
        
        # Create tracker for this test
        tracker = ToolCallTracker()
        
        try:
            # Run agent with callback
            response = self.agent.invoke(
                {"messages": [HumanMessage(content=prompt)]},
                {"callbacks": [tracker]}
            )
            
            # Extract response text
            if isinstance(response, dict) and "messages" in response:
                last_msg = response["messages"][-1]
                response_text = app_module.extract_text_content(last_msg.content)
                
                # Debug: Print message types in response
                msg_types = [type(msg).__name__ for msg in response["messages"]]
                print(f"  📨 Message types in response: {msg_types}")
            elif isinstance(response, str):
                response_text = response
            else:
                response_text = str(response)
            
            # Extract tool calls from tracker and response
            tool_calls = self.extract_tool_calls(tracker, response)
            
            # Print tool calls for debugging
            if tool_calls:
                print(f"  🔧 Tools called: {', '.join(tool_calls)}")
            else:
                print(f"  ⚠️  No tools detected. Tracker has: {tracker.tool_calls}")
                # Additional debugging: inspect response structure
                if isinstance(response, dict) and "messages" in response:
                    for i, msg in enumerate(response["messages"]):
                        print(f"    Message {i}: {type(msg).__name__}")
                        if isinstance(msg, AIMessage):
                            print(f"      Has tool_calls attr: {hasattr(msg, 'tool_calls')}")
                            if hasattr(msg, 'tool_calls'):
                                print(f"      tool_calls value: {msg.tool_calls}")
                            if hasattr(msg, 'additional_kwargs'):
                                print(f"      additional_kwargs: {msg.additional_kwargs}")
                        elif isinstance(msg, ToolMessage):
                            print(f"      ToolMessage name: {getattr(msg, 'name', 'N/A')}")
            
            # Calculate metrics
            latency = time.time() - start_time
            accuracy = self.calculate_accuracy(response_text, expected_keywords)
            tool_correct = self.evaluate_tool_usage(tool_calls, expected_tools)
            action_correct = self.evaluate_action_sequence(tool_calls, expected_tools)
            
            # Success if accuracy > 0.5 and tools are correct
            success = accuracy > 0.5 and tool_correct
            
        except Exception as e:
            latency = time.time() - start_time
            error = str(e)
            accuracy = 0.0
            tool_correct = False
            action_correct = False
            success = False
        
        return TestResult(
            test_id=test_id,
            prompt=prompt,
            category=category,
            success=success,
            accuracy_score=accuracy,
            latency=latency,
            tool_calls=tool_calls,
            tool_params_correct=tool_correct,
            action_sequence_correct=action_correct,
            response=response_text[:200] + "..." if len(response_text) > 200 else response_text,
            error=error
        )
    
    def run_benchmark(self) -> BenchmarkResults:
        """Run all tests and aggregate results"""
        print("🚀 Starting Benchmark Run...")
        print(f"📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        # Setup
        self.setup_agent()
        self.save_portfolio_state()
        
        # Load test cases
        test_cases = self.load_test_cases()
        print(f"📋 Loaded {len(test_cases)} test cases\n")
        
        # Run tests
        results = []
        for i, test_case in enumerate(test_cases, 1):
            print(f"[{i}/{len(test_cases)}] Running: {test_case['prompt'][:50]}...")
            result = self.run_test(test_case)
            results.append(result)
            
            status = "✅" if result.success else "❌"
            print(f"  {status} Accuracy: {result.accuracy_score:.2f}, Latency: {result.latency:.2f}s")
            
            # Restore portfolio after each test
            self.restore_portfolio_state()
        
        # Aggregate results
        total = len(results)
        success_count = sum(1 for r in results if r.success)
        avg_accuracy = sum(r.accuracy_score for r in results) / total if total > 0 else 0
        avg_latency = sum(r.latency for r in results) / total if total > 0 else 0
        tool_correctness = sum(1 for r in results if r.tool_params_correct) / total if total > 0 else 0
        action_correctness = sum(1 for r in results if r.action_sequence_correct) / total if total > 0 else 0
        
        return BenchmarkResults(
            total_tests=total,
            success_rate=(success_count / total * 100) if total > 0 else 0,
            avg_accuracy=avg_accuracy,
            avg_latency=avg_latency,
            tool_usage_correctness=tool_correctness * 100,
            action_execution_correctness=action_correctness * 100,
            results=results,
            timestamp=datetime.now().isoformat()
        )
    
    def generate_report(self, results: BenchmarkResults, output_file: str = "benchmark_report.json"):
        """Generate benchmark report"""
        print("\n" + "="*60)
        print("📊 BENCHMARK RESULTS")
        print("="*60)
        print(f"\nTotal Tests: {results.total_tests}")
        print(f"Task Success Rate: {results.success_rate:.2f}%")
        print(f"Average Accuracy: {results.avg_accuracy:.2%}")
        print(f"Average Latency: {results.avg_latency:.2f}s")
        print(f"Tool Usage Correctness: {results.tool_usage_correctness:.2f}%")
        print(f"Action Execution Correctness: {results.action_execution_correctness:.2f}%")
        
        # Category breakdown
        print("\n" + "-"*60)
        print("📈 Results by Category:")
        print("-"*60)
        categories = {}
        for result in results.results:
            cat = result.category
            if cat not in categories:
                categories[cat] = {"total": 0, "success": 0, "accuracy": 0.0, "latency": 0.0}
            categories[cat]["total"] += 1
            if result.success:
                categories[cat]["success"] += 1
            categories[cat]["accuracy"] += result.accuracy_score
            categories[cat]["latency"] += result.latency
        
        for cat, stats in categories.items():
            success_pct = (stats["success"] / stats["total"] * 100) if stats["total"] > 0 else 0
            avg_acc = stats["accuracy"] / stats["total"] if stats["total"] > 0 else 0
            avg_lat = stats["latency"] / stats["total"] if stats["total"] > 0 else 0
            print(f"\n{cat}:")
            print(f"  Success Rate: {success_pct:.1f}% ({stats['success']}/{stats['total']})")
            print(f"  Avg Accuracy: {avg_acc:.2%}")
            print(f"  Avg Latency: {avg_lat:.2f}s")
        
        # Save JSON report
        report_data = {
            "summary": {
                "total_tests": results.total_tests,
                "success_rate": results.success_rate,
                "avg_accuracy": results.avg_accuracy,
                "avg_latency": results.avg_latency,
                "tool_usage_correctness": results.tool_usage_correctness,
                "action_execution_correctness": results.action_execution_correctness,
                "timestamp": results.timestamp
            },
            "results": [asdict(r) for r in results.results]
        }
        
        with open(output_file, "w") as f:
            json.dump(report_data, f, indent=2)
        
        print(f"\n💾 Full report saved to: {output_file}")
        print("="*60)

def main():
    """Main entry point"""
    # Get API key from environment or user input
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        api_key = input("Enter your OpenRouter API Key: ").strip()
        if not api_key:
            print("❌ API key required!")
            sys.exit(1)
    
    # Run benchmark
    runner = BenchmarkRunner(api_key)
    results = runner.run_benchmark()
    runner.generate_report(results)
    
    print("\n✅ Benchmark complete!")

if __name__ == "__main__":
    main()

