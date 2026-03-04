#!/bin/bash
set -e

echo "=== jobkit setup ==="
echo ""

# Check Docker
if ! command -v docker &> /dev/null; then
    echo "Docker Desktop is required but not installed."
    echo "Download it at: https://www.docker.com/products/docker-desktop/"
    echo ""
    echo "Install Docker Desktop, then run this script again."
    exit 1
fi

if ! docker info &> /dev/null 2>&1; then
    echo "Docker Desktop is installed but not running. Please start it first."
    exit 1
fi

echo "Building jobkit image..."
docker build -t jobkit .

mkdir -p ~/jobkit-data

echo ""
echo "Starting setup wizard..."
docker run -it -v ~/jobkit-data:/data jobkit setup

echo ""
echo "=== Setup complete! ==="
echo ""
echo "Quick reference:"
echo "  docker run -it -v ~/jobkit-data:/data jobkit run              - scan job boards"
echo "  docker run -it -v ~/jobkit-data:/data jobkit status           - check pipeline stats"
echo "  docker run -it -v ~/jobkit-data:/data jobkit resume 'Company' - generate tailored resume"
echo "  docker run -d  -v ~/jobkit-data:/data jobkit schedule         - start automatic scans"
echo ""
echo "Tip: Create a shell alias for convenience:"
echo '  alias jobkit="docker run -it -v ~/jobkit-data:/data jobkit"'
