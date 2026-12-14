FROM eclipse-temurin:11-jdk-jammy
ARG HADOOP_VERSION=3.4.2
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates procps tini python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp
RUN curl -fSL --retry 3 https://archive.apache.org/dist/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz -o hadoop.tgz \
    && curl -fSL --retry 3 https://archive.apache.org/dist/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz.sha512 -o hadoop.sha512 \
    && EXPECTED="$(grep -Eo '[a-fA-F0-9]{128}' hadoop.sha512 | head -n 1)" \
    && test -n "$EXPECTED" && echo "$EXPECTED  hadoop.tgz" | sha512sum -c - \
    && tar -xzf hadoop.tgz -C /opt && mv /opt/hadoop-${HADOOP_VERSION} /opt/hadoop \
    && rm hadoop.tgz hadoop.sha512 \
    && useradd -m -u 10001 hadoop && mkdir -p /data/nn /data/dn /opt/hadoop/logs \
    && chown -R hadoop:hadoop /data /opt/hadoop
ENV HADOOP_HOME=/opt/hadoop HADOOP_CONF_DIR=/opt/hadoop/etc/hadoop
ENV HADOOP_COMMON_HOME=/opt/hadoop HADOOP_HDFS_HOME=/opt/hadoop HADOOP_YARN_HOME=/opt/hadoop HADOOP_MAPRED_HOME=/opt/hadoop
ENV PATH=/opt/hadoop/bin:/opt/hadoop/sbin:${PATH}
COPY --chown=hadoop:hadoop infra/conf/ /opt/hadoop/etc/hadoop/
COPY --chown=hadoop:hadoop infra/entrypoint.sh /opt/lab/entrypoint.sh
COPY --chown=hadoop:hadoop analytics/ /app/
RUN sed -i 's/\r$//' /opt/lab/entrypoint.sh && chmod +x /opt/lab/entrypoint.sh
USER hadoop
WORKDIR /home/hadoop
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/lab/entrypoint.sh"]
