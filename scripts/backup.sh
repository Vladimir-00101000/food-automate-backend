#!/bin/bash

# Check if environment argument is provided
if [ -z "$1" ]; then
    echo "Usage: $0 [dev|prod]"
    exit 1
fi

# Check if repo directory argument is provided
if [ -z "$2" ]; then
    exit 1
fi

# Check if pg_dump path argument is provided
if [ -z "$3" ]; then
    exit 1
fi

# Get the pg_dump path
PG_DUMP_PATH="$3"

# Get the root directory of the GitHub repo
REPO_ROOT="$2"

# Determine the correct .env file based on the argument
ENV_FILE="$REPO_ROOT/scripts/.env.$1"

# Load the environment variables
if [ -f "$ENV_FILE" ]; then
    source "$ENV_FILE"
else
    echo "Error: Environment file $ENV_FILE not found!"
    exit 1
fi

# Backup directory information
BACKUP_DIR="$REPO_ROOT/backups/$1"
BACKUP_FILE="$BACKUP_DIR/db_backup_$(date +%d-%m-%Y).sql"

# Ensure the backup directory exists
mkdir -p "$BACKUP_DIR"

# Set PGPASSWORD environment variable (temporary for pg_dump)
export PGPASSWORD="$DB_PASSWORD"

# Use full path to pg_dump
"$PG_DUMP_PATH" -h "$DB_HOST" -U "$DB_USERNAME" -d "$DB_NAME" -p "$DB_PORT" > "$BACKUP_FILE"

# Unset PGPASSWORD for security
unset PGPASSWORD

echo "Backup saved to: $BACKUP_FILE"
