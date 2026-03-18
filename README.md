# food-automate-backend

# Setting Up Automated Database Backups with setup_cron.sh
This script runs the backup every midnight. Adjust the cron schedule inside setup_cron.sh if needed.

## Usage

### 1. Update environent parameters
View `/scripts/.env.example` and create `.env.dev` or `.env.prod` files inside `/scripts` with the same parameters and override them.

### 2. Grant Execution Permission
Make sure the script has execution permissions:
```sh
chmod +x scripts/setup_cron.sh
```

### 3. Run the Setup Script
To schedule the backup for a specific environment (dev or prod):
```sh
./scripts/setup_cron.sh dev
```
OR:
```sh
./scripts/setup_cron.sh prod
```

### 4. Verify the Cron Job
To check if the cron job was successfully added:
```sh
crontab -l
```

## Logs & Debugging
Logs are stored in the logs/ directory inside your repository.