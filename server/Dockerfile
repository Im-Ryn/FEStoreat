# Stage 1: build
FROM eclipse-temurin:21-jdk AS build
WORKDIR /app
COPY . .
# Perbaiki line ending Windows (CRLF) dan izin eksekusi gradlew
RUN sed -i 's/\r$//' gradlew && chmod +x gradlew
RUN ./gradlew buildFatJar --no-daemon

# Stage 2: run
FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=build /app/build/libs/*-all.jar app.jar
EXPOSE 8080
CMD ["java", "-jar", "app.jar"]