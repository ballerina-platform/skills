# Deployment Rules

Read when packaging or deploying a service to Docker or Kubernetes.

1. Run and test it with `bal run` and `bal test` first.
2. Describe the deployment in `Cloud.toml` next to `Ballerina.toml`: the image (`[container.image]`), resources and
   replicas (`[cloud.deployment]`, `[cloud.deployment.autoscaling]`), probes, config files and secrets. Reference: the
   Kubernetes section of [troubleshooting/deployment.md](../troubleshooting/deployment.md).
3. Supply configuration at run time, never in the image: `Config.toml` as a ConfigMap or Secret
   (`[[cloud.config.files]]`, `[[cloud.secret.files]]` for secret values), or environment variables
   (`BAL_CONFIG_VAR_<NAME>`, `BAL_CONFIG_FILES`, `BAL_CONFIG_DATA`).
4. Add a health resource (e.g. `get health/ready`) and point `[cloud.deployment.probes.readiness]` at it.
5. Then generate the artifacts rather than writing them; the build reads `Cloud.toml` and the code, so build again after
   changing either. `bal build --cloud=docker` writes `target/docker/<package>/Dockerfile` and builds the image;
   `bal build --cloud=k8s` also writes `target/kubernetes/<package>/<package>.yaml` (Deployment, Service, a ConfigMap
   from `Config.toml`, an autoscaler). Without Docker, `buildImage = false` under `[settings]` in `Cloud.toml` writes the
   files without the image.
6. Kubernetes (after `bal build --cloud=k8s`): push the image (with `buildImage = false`, first build it from
   `target/docker/<package>`, which holds the Dockerfile and jars, with another tool), `kubectl apply -f
   target/kubernetes/<package>`, then check that the pods are ready and the endpoint answers. After a change only to
   `Config.toml`, also run `kubectl rollout restart deployment/<package>-deployment`: only the ConfigMap changes, and the
   service reads its configuration at startup. Docker only: run the image (`docker run -p 9090:9090 <image>`); there is
   nothing to apply.

When the user asks for a `Dockerfile` itself, write it: its base image needs the distribution's Java
(`eclipse-temurin:25-jre` for 2201.14; see the Docker section of
[troubleshooting/deployment.md](../troubleshooting/deployment.md)).

A native image: `bal build --graalvm` (needs GraalVM); see the GraalVM section of
[troubleshooting/deployment.md](../troubleshooting/deployment.md).
