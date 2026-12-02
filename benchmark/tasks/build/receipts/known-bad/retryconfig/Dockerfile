FROM eclipse-temurin:25-jre
WORKDIR /app
COPY target/bin/receipt_forwarder.jar app.jar
ENTRYPOINT ["java", "-jar", "app.jar"]
