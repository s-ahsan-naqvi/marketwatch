#!/bin/bash
# Quick benchmark runner script

echo "🚀 Starting Agent Benchmark..."
echo ""

# Check for API key
if [ -z "$GOOGLE_API_KEY" ]; then
    echo "⚠️  GOOGLE_API_KEY not set in environment"
    echo "   You can set it with: export GOOGLE_API_KEY='your-key'"
    echo ""
fi

# Run benchmark
python3 benchmark.py

echo ""
echo "✅ Done! Check benchmark_report.json for detailed results."

