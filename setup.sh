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

# Install the jobkit wrapper script
INSTALL_DIR="/usr/local/bin"
WRAPPER_PATH="$INSTALL_DIR/jobkit"

echo ""
echo "Installing jobkit command..."
if [ -w "$INSTALL_DIR" ]; then
    cat > "$WRAPPER_PATH" << 'WRAPPER'
#!/bin/bash
# jobkit - job search automation toolkit
# https://github.com/your-repo/jobkit

CMD="${1:-help}"

case "$CMD" in
    schedule)
        # Schedule runs detached in the background
        shift
        docker run -d --name jobkit-scheduler --restart unless-stopped \
            -v ~/jobkit-data:/data jobkit schedule "$@"
        echo "Scheduler started. View logs with: docker logs jobkit-scheduler"
        ;;
    help|--help|-h)
        echo "Usage: jobkit <command>"
        echo ""
        echo "Commands:"
        echo "  setup          - set up your job search profile"
        echo "  run            - scan job boards now"
        echo "  status         - check pipeline stats"
        echo "  resume <name>  - generate a tailored resume"
        echo "  cover-letter   - generate a cover letter"
        echo "  render <file>  - convert markdown to PDF"
        echo "  schedule       - start automatic daily scans"
        echo "  config         - show current configuration"
        echo "  reset          - reset all data and start over"
        ;;
    *)
        docker run -it -v ~/jobkit-data:/data jobkit "$@"
        ;;
esac
WRAPPER
    chmod +x "$WRAPPER_PATH"
    echo "Installed: $WRAPPER_PATH"
else
    echo "Need permission to install to $INSTALL_DIR."
    sudo bash -c "cat > '$WRAPPER_PATH'" << 'WRAPPER'
#!/bin/bash
CMD="${1:-help}"
case "$CMD" in
    schedule)
        shift
        docker run -d --name jobkit-scheduler --restart unless-stopped \
            -v ~/jobkit-data:/data jobkit schedule "$@"
        echo "Scheduler started. View logs with: docker logs jobkit-scheduler"
        ;;
    help|--help|-h)
        echo "Usage: jobkit <command>"
        echo ""
        echo "Commands:"
        echo "  setup          - set up your job search profile"
        echo "  run            - scan job boards now"
        echo "  status         - check pipeline stats"
        echo "  resume <name>  - generate a tailored resume"
        echo "  cover-letter   - generate a cover letter"
        echo "  render <file>  - convert markdown to PDF"
        echo "  schedule       - start automatic daily scans"
        echo "  config         - show current configuration"
        echo "  reset          - reset all data and start over"
        ;;
    *)
        docker run -it -v ~/jobkit-data:/data jobkit "$@"
        ;;
esac
WRAPPER
    sudo chmod +x "$WRAPPER_PATH"
    echo "Installed: $WRAPPER_PATH"
fi

echo ""
echo "Starting setup wizard..."
docker run -it -v ~/jobkit-data:/data jobkit setup

echo ""
echo "=== Setup complete! ==="
echo ""
echo "You can now use jobkit from any terminal:"
echo "  jobkit run              - scan job boards"
echo "  jobkit status           - check pipeline stats"
echo "  jobkit resume 'Company' - generate tailored resume"
echo "  jobkit schedule         - start automatic daily scans"
