#!/bin/bash

echo "Installing mobile-agent-bench..."

# Check if mobile-agent-bench directory exists
if [ ! -d "../mobile-agent-bench" ]; then
    echo "Error: mobile-agent-bench directory not found in parent directory"
    echo "Please make sure you have cloned the mobile-agent-bench repository"
    exit 1
fi

# Navigate to mobile-agent-bench directory
cd ../mobile-agent-bench

# Build the package
echo "Building mobile-agent-bench package..."
python -m build

# Check if build was successful
if [ ! -f "dist/mobile_agent_benchmark-0.0.1-py3-none-any.whl" ]; then
    echo "Error: Build failed. Please check the build output above."
    exit 1
fi

# Install the package
echo "Installing mobile-agent-bench package..."
pip install dist/mobile_agent_benchmark-0.0.1-py3-none-any.whl

echo "Installation completed successfully!"
echo ""
echo "You can now run the benchmark with:"
echo "python run_visidroid_benchmark.py --app your_app --is_emulator" 