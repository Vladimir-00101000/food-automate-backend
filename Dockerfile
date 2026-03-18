FROM python:3.12-slim

RUN pip install poetry && poetry config virtualenvs.create false

WORKDIR /food-automate-backend

COPY pyproject.toml app.py ./
RUN poetry install --without dev

COPY src ./src

CMD ["python3", "app.py"]