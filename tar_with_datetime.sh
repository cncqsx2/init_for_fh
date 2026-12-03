#!/bin/bash

# Arrays to hold tar options
TAR_OPTS=()
TARGET=""
MAX_SIZE=""

# Parse arguments: collect tar options before the target path
while [ $# -gt 0 ]; do
    case "$1" in
        -X|--exclude|--exclude-from|--exclude-tag|--exclude-tag-all|--exclude-tag-under)
            TAR_OPTS+=("$1" "$2")
            shift 2
            ;;
        --exclude=*|--exclude-from=*|--exclude-tag=*|--exclude-tag-all=*|--exclude-tag-under=*)
            TAR_OPTS+=("$1")
            shift
            ;;
        --exclude-caches|--exclude-vcs)
            TAR_OPTS+=("$1")
            shift
            ;;
        --max-size=*)
            MAX_SIZE="${1#*=}"
            shift
            ;;
        -*)
            echo "Error: Unknown option $1"
            echo "Usage: $0 [tar_options...] <directory_or_file>"
            exit 1
            ;;
        *)
            if [ -z "$TARGET" ]; then
                TARGET="$1"
            else
                echo "Error: Unexpected argument: $1"
                echo "Usage: $0 [tar_options...] <directory_or_file>"
                exit 1
            fi
            shift
            ;;
    esac
done

# Check if a target was provided
if [ -z "$TARGET" ]; then
    echo "Usage: $0 [tar_options...] <directory_or_file>"
    exit 1
fi

# Check if the target exists
if [ ! -e "$TARGET" ]; then
    echo "Error: $TARGET does not exist"
    exit 1
fi

# Get current date and time in YYYY-MM-DD_HH-MM format
DATETIME=$(date +"%Y-%m-%d_%H-%M")

# Extract just the basename for the archive name
BASENAME=$(basename "$TARGET")

# Create the archive name with timestamp
ARCHIVE_NAME="${BASENAME}_${DATETIME}.tar.xz"

# Create the compressed tar archive
if [ -n "$MAX_SIZE" ]; then
    TMPFILE=$(mktemp)
    find "$TARGET" -type f -not -size +"$MAX_SIZE" > "$TMPFILE"
    if [ ! -s "$TMPFILE" ]; then
        echo "Error: No files found within size limit"
        rm -f "$TMPFILE"
        exit 1
    fi
    tar Jcfv "$ARCHIVE_NAME" "${TAR_OPTS[@]}" --files-from="$TMPFILE"
    rm -f "$TMPFILE"
else
    tar Jcfv "$ARCHIVE_NAME" "${TAR_OPTS[@]}" "$TARGET"
fi

echo "Created archive: $ARCHIVE_NAME"
