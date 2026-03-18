#!/bin/bash

# Check if environment argument is provided
if [ -z "$1" ]; then
    echo "Usage: $0 [dev|prod]"
    exit 1
fi

# Set paths
REPO_ROOT=$(git rev-parse --show-toplevel)
BACKUP_SCRIPT="$REPO_ROOT/scripts/backup.sh"
LOG_DIR="$REPO_ROOT/logs"
LOG_FILE="$LOG_DIR/backup_log.txt"
ENVIRONMENT="$1"

PG_DUMP_PATH=$(which pg_dump)

# Check if pg_dump was found
if [ -z "$PG_DUMP_PATH" ]; then
    echo "Error: pg_dump not found! Install PostgreSQL client."
    exit 1
fi

# Ensure the backup script is executable
chmod +x "$BACKUP_SCRIPT"

# Ensure the backup directory exists
mkdir -p "$LOG_DIR"

# Define the cron job
CRON_JOB="0 0 * * * /bin/bash $BACKUP_SCRIPT $ENVIRONMENT $REPO_ROOT $PG_DUMP_PATH >> $LOG_FILE 2>&1"

# Check if the cron job already exists
crontab -l | grep -F "$BACKUP_SCRIPT" >/$ENVIRONMENT/null

if [ $? -eq 0 ]; then
    echo "Cron job already exists. No changes made."
else
    # Add the cron job
    (crontab -l 2>/$1/null; echo "$CRON_JOB") | crontab -
    echo "Cron job added successfully."
fi

# Restart cron service (optional, depending on system)
# if [[ "$OSTYPE" == "linux-gnu"* ]]; then
#     sudo systemctl restart cron 2>/$ENVIRONMENT/null || sudo service cron restart 2>/$ENVIRONMENT/null
#     echo "Cron service restarted."
# fi

echo "Setup complete. Your backup script is scheduled to run at midnight."
