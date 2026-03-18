#!/usr/bin/env python3
import os
import subprocess
import pandas as pd
import matplotlib.pyplot as plt

# 1) Какие нагрузки прогоняем
loads = [100,500,750,1000,1500,2000,5000,7500,100000]
results = []

for load in loads:
    prefix = f"lt_{load}"

    env = os.environ.copy()
    env["TASK_COUNT"] = "1000"
    env["LOAD_DB_TASKS"] = str(load)

    subprocess.run([
        "locust", "-f", "locustfile.py",
        "--headless",
        "-u", "1", "-r", "1",
        "--run-time", "5m",
        f"--csv={prefix}"
    ], check=True, env=env)

    df = pd.read_csv(f"{prefix}_stats.csv")
    avg = float(df.loc[df['Name']=="Aggregated", 'Average Response Time'].iloc[0])
    results.append((load, avg))

# 2) объединяем и сохраняем
df_all = pd.DataFrame(results, columns=['load', 'avg_response_time_ms'])
df_all.to_csv("results.csv", index=False)
# 3) строим график
plt.figure()
plt.plot(df_all['load'], df_all['avg_response_time_ms'], marker='o')
plt.xlabel('Количество тасков в БД (load)')
plt.ylabel('Среднее время отклика, мс')
plt.title('Время отклика vs нагрузка')
plt.grid(True)
plt.tight_layout()
plt.savefig("response_vs_load.png", dpi=150)
