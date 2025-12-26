# Quick Agent Benchmarking

A simple, **ready-to-run** benchmarking system for the MarketWatch AI Analyst agent. No setup required - just run it!

## Quick Start (30 seconds)

1. **Set your API key**:
   ```bash
   export GOOGLE_API_KEY="your-api-key-here"
   ```

2. **Run the benchmark**:
   ```bash
   python benchmark.py
   ```
   
   Or use the shell script:
   ```bash
   ./run_benchmark.sh
   ```

That's it! The benchmark will:
- ✅ Run all test cases automatically (12 curated tests)
- ✅ Calculate all 5 required metrics
- ✅ Generate a report (console output + JSON file)
- ✅ Complete in one go (no multi-week plan needed!)

## Metrics Measured

1. **Task Success Rate**: Percentage of tasks completed successfully
2. **Task Accuracy**: Keyword-based accuracy scoring
3. **Action Execution Correctness**: Validates action sequences
4. **Tool Usage Correctness**: Checks if correct tools are used
5. **Latency**: Time to complete each task

## Output

- **Console**: Real-time progress and summary
- **benchmark_report.json**: Detailed results with all test cases

## Test Cases

The benchmark uses a curated set of test cases covering:
- Portfolio management (basic queries, analysis)
- Market news analysis
- Stock research
- Complex multi-step workflows

## Customization

Edit `benchmark.py` to:
- Add more test cases in `load_test_cases()`
- Adjust accuracy thresholds
- Modify expected tools/keywords
- Change report format

## Notes

- ✅ Portfolio state is automatically restored after each test
- ✅ Tests run sequentially (one at a time)
- ✅ Each test is independent
- ✅ Errors are captured and reported
- ✅ No external dependencies beyond what's in app.py
- ✅ Works with existing agent setup - no modifications needed

## Example Output

```
🚀 Starting Benchmark Run...
📅 2024-01-15 10:30:00

📋 Loaded 12 test cases

[1/12] Running: Show me my current portfolio...
  ✅ Accuracy: 0.85, Latency: 2.34s
[2/12] Running: What stocks do I own?...
  ✅ Accuracy: 0.90, Latency: 2.12s
...

============================================================
📊 BENCHMARK RESULTS
============================================================

Total Tests: 12
Task Success Rate: 83.33%
Average Accuracy: 78.50%
Average Latency: 3.45s
Tool Usage Correctness: 91.67%
Action Execution Correctness: 83.33%
```

