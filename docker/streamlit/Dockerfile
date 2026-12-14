FROM python:3.11-slim

WORKDIR /opt/enem

RUN pip install --no-cache-dir \
    streamlit>=1.39.0 \
    plotly>=5.24.0 \
    pandas>=2.2.0 \
    pyarrow>=17.0.0 \
    boto3>=1.35.0

EXPOSE 8501

CMD ["streamlit", "run", "/opt/enem/src/dashboard/app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
