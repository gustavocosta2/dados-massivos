#!/bin/sh
set -e
python3 /opt/spark/work-dir/spark_job_runner.py &
exec /opt/spark/bin/spark-class org.apache.spark.deploy.master.Master
