# [Weekly 5-Min Tech Talk] Docker: Shipping the Environment, Not Just the Code

<table>
  <tbody><tr><td><b>Presenter</b></td><td>Olivia Lee</td></tr></tbody>
  <tbody><tr><td><b>Date</b></td><td>2026-12-23</td></tr></tbody>
  <tbody><tr><td><b>Keywords</b></td><td>Docker, Container, Image, Dockerfile, Layer, Registry, Volume, Port Mapping, Docker Compose</td></tr></tbody>
  <tbody><tr><td><b>Series</b></td><td>Web Deployment, Deep Dives — 3 of 3 (follows Parts 1–2)</td></tr></tbody>
</table>

---

## TL;DR
Docker lets you deploy **the code and its runtime environment as one bundle (an image)**, not just the code.
Instead of matching the Node version on the server and running `npm ci` and a build there again, the server pulls an image that is already built and only runs it. That means fewer "it works on my machine but not on the server" moments, and a rollback becomes running the previous image again.
This note covers what images and containers are, how a container differs from a VM, how ports, data, and environment variables change inside a container, and what Docker does not solve.

## Why This Topic
- Parts 1–2 were about *how requests and code reach the server*. The server-internals note was about *how programs listen inside the server*. The certificates note was about *how we trust that connection*. This last part is about a tool that changes **how a program is run on the server in the first place**.
- Deployment so far meant: connect to the server, pull the code, install dependencies, build, restart the process. The result depends on the state of the server (Node version, installed packages, leftover files).
- Questions this note tries to answer: How is a container different from a virtual machine? Who is `localhost` inside a container? What happens to data when a container is removed? With Docker, what happens to nginx, pm2, and certificates?

## Core Concepts
- **Image:** A read-only bundle of everything needed to run the app (code, runtime, libraries, config). Once built, its content doesn't change.
- **Container:** A running image. It is a process isolated from the other processes on the host. One image can start many containers.
- **Dockerfile:** The file that lists how to build an image, one line at a time: which base to start from, what to copy, what to run.
- **Registry:** A storage service you push images to and pull them from. Docker Hub and GitHub Container Registry (GHCR) are examples.

If a server is a building, an image is **a prefab office kit with the furniture already inside**, a container is **a room set up from that kit and in use**, a Dockerfile is **the instructions for making the kit**, and a registry is **the warehouse that stores kits**. You don't redo the interior in every building. You bring in a finished room.

```text
Dockerfile ──(build)──▶ Image ──(push)──▶ Registry ──(pull)──▶ Server ──(run)──▶ Container
 kit instructions       office kit         warehouse           building          room in use
```

## Deep Dive

### 1. [Comparison] Deploying without Docker vs. with Docker

| | Without Docker (the way so far) | With Docker |
| :--- | :--- | :--- |
| What the server needs | Node, a package manager, pm2, and whatever runtime each app needs | Docker (the app's runtime is inside the image) |
| What goes to the server | Source code | An image that is already built |
| Where the build runs | On the server | On my machine or in CI |
| Environment differences | Versions and installed packages can differ per server | The files and runtime inside the image are the same everywhere (the kernel and CPU architecture come from the host) |
| Rollback | Check out the previous commit, install and build again | Run the previous image tag again |
| Two apps on different Node versions | Manage it yourself with nvm or similar | Each app carries its own version inside its image |

The key point is that **build and run are separated**. The server is no longer where you build. It is where you pull and run.

### 2. [Comparison] Container vs. virtual machine (VM)

Both are "isolated environments," but they isolate at different layers.

```text
      Virtual machines                      Containers
┌──────────┐ ┌──────────┐        ┌──────────┐ ┌──────────┐
│  App A   │ │  App B   │        │  App A   │ │  App B   │
│ Guest OS │ │ Guest OS │        │ Libraries│ │ Libraries│
└──────────┘ └──────────┘        └──────────┘ └──────────┘
┌───────────────────────┐        ┌───────────────────────┐
│      Hypervisor       │        │ Docker (container     │
│                       │        │ runtime)              │
├───────────────────────┤        ├───────────────────────┤
│        Host OS        │        │ Host OS (shared       │
│                       │        │ kernel)               │
└───────────────────────┘        └───────────────────────┘
```

| | Virtual machine | Container |
| :--- | :--- | :--- |
| Unit of isolation | A whole OS, kernel included | A process |
| Kernel | Each VM has its own | Shares the host kernel |
| Weight | Carries a full OS, so it is large and has to boot | No OS boot, so it is light and starts fast |
| Isolation strength | Strong | Weaker than a VM, because the kernel is shared |

- A container is not a "small VM." It is **a process with isolation applied**. Linux kernel namespaces (which split what a process can see) and cgroups (which limit how much it can use) provide that isolation.
- In building terms, a VM is another building put up on the same lot, and a container is a room partitioned inside the same building. Rooms share the building's power and water (the kernel).
- Linux containers need a Linux kernel. That is why Docker Desktop on macOS and Windows uses a Linux VM internally to run Linux containers. Images are built per CPU architecture, so to use an image built on an Apple Silicon Mac (arm64) on an amd64 server, build it with `--platform linux/amd64`.

### 3. [Anatomy] An image is stacked in layers

Dockerfile instructions run from top to bottom, and each instruction that changes the filesystem (`RUN`, `COPY`, `ADD`) adds one **layer**. Docker caches each layer and skips an instruction when the instruction and its input files are unchanged.

```text
FROM node:24-alpine           ← base (rarely changes)
COPY package*.json ./         ← dependency list (changes sometimes)
RUN npm ci                    ← install dependencies (slow)
COPY . .                      ← source code (changes every time)
RUN npm run build             ← build
```

- **The cache breaks from the changed line all the way down.** So put what changes least at the top and what changes most at the bottom.
- If `COPY . .` sits above `npm ci`, editing one line of code reinstalls every dependency. That is why `package.json` is copied first.
- **Multi-stage build:** Split the build stage from the run stage, and copy only the output into the run stage. Build tools and devDependencies don't end up in the final image, so the image is smaller.
- **`.dockerignore`:** Keeps files like `node_modules`, `.git`, and `.env` out of the build. Builds get faster, and secrets are less likely to slip into the image.
- A file that went into a layer **stays in that layer even if a later line deletes it.** If you `COPY` a secret or put it in `ENV`, anyone who pulls the image can read it.

### 4. [Anatomy] Ports and localhost in a container

The server-internals note said "`localhost` means yourself." A container has **its own network space**, so `localhost` inside a container is not the server. It is **that container**.

```text
Internet ──▶ [Server :443] nginx ──▶ [Server 127.0.0.1:3000] ══ published port ══▶ [Container :3000] App
                                        (-p 127.0.0.1:3000:3000)
```

| Situation | What happens | Fix |
| :--- | :--- | :--- |
| No port is published | The server's `localhost:3000` does not reach the container | Publish it with `-p host_port:container_port` |
| The app listens only on `127.0.0.1` inside the container | Even with a published port, it can't receive requests from outside the container | Listen on `0.0.0.0` inside the container |
| The app container connects to Redis at `localhost:6379` | It looks inside its own container and fails | Put both on the same Docker network and use the service name (`redis:6379`) |
| Published with `-p 3000:3000` | Open on every address of the server. Unless something in front of the server (such as a cloud firewall) blocks it, port 3000 is reachable directly from outside | To force traffic through nginx, use `-p 127.0.0.1:3000:3000` |

- In building terms, each room (container) has its own door numbers, and `-p` builds **a corridor from a building door to a room door**.
- **Watch out:** Ports published by Docker don't go through `ufw` rules. Even if `ufw` blocks port 3000, `-p 3000:3000` opens it to the outside. For ports that don't need outside access, add `127.0.0.1:` or don't publish them at all.
- Containers started together with Compose join the same network and reach each other by service name without publishing ports on the host. Something used only internally, like Redis, has no reason to publish a port.

### 5. [Anatomy] Keep data and environment variables outside the image

Files a container writes while running belong to that container only. They survive a stop and start, but **they are gone when the container is removed and created again.** Every deploy creates a new container, so data you need to keep has to live outside it.

| Method | What it is | When to use it |
| :--- | :--- | :--- |
| Volume | Storage managed by Docker, attached to the container | Database data, Redis dump files, uploaded files |
| Bind mount | A folder on the server attached to the container as it is | Config files, live source reload during development |
| Nothing | Written only inside the container | Temporary files that can disappear |

In building terms, a room (container) should be removable and replaceable at any time, so things worth keeping go in **the building's storage room (a volume)**, not in the room.

Environment variables follow the same rule. An image should be the same everywhere, so values that differ per environment are passed in at run time.

| Kind of value | When it goes in | How |
| :--- | :--- | :--- |
| Same in every environment | At build time | `ENV` in the Dockerfile |
| Differs per environment, or secret | At run time | `-e`, `--env-file`, or `environment` / `env_file` in Compose |

**A catch in Next.js:** Variables that start with `NEXT_PUBLIC_` are written into the browser bundle **at build time**, not at run time. Changing them with `-e` when the container starts has no effect. If the test and production API URLs are `NEXT_PUBLIC_` variables, you either build a separate image per environment or change the design so the server hands that value to the client.

### 6. [Flow] How the deploy flow changes

The CI/CD step from Part 2, "connect to the server and build there automatically," becomes "build an image, push it, and let the server pull and run it."

```text
[Without Docker]
git push ─▶ CI connects to the server ─▶ git pull ─▶ npm ci ─▶ build ─▶ pm2 restart
                                         └────────── all of this runs on the server ──────────┘

[With Docker]
git push ─▶ CI builds the image ─▶ push to registry ─▶ server pulls ─▶ replace the container
            └── finished outside the server ──┘        └── the server only pulls and runs ──┘
```

- **Build once, run in many places:** The exact image checked on the test server goes to production. Cases like "it worked on test, but rebuilding on production changed something" become less common. Environment variables and data still differ per environment. (The `NEXT_PUBLIC_` values above are the exception.)
- **Tags mark versions:** Give images a tag such as `1.4.2` or a commit hash. With only `latest`, you can't tell what is running now or what to roll back to.
- **Rollback:** Start the container again from the previous tag. Nothing is rebuilt on the server.
- **No build load on the server:** You avoid running out of memory while building on a small server. In exchange, you need a registry to store images and disk space on the server.

### 7. [Comparison] With Docker, what happens to nginx, pm2, and certificates

| Component | Role so far | With Docker |
| :--- | :--- | :--- |
| nginx (front desk) | Routes requests to the right port by domain, handles TLS | **Can stay as it is.** Only the target changes, from a process started by pm2 to a port published by a container |
| pm2 (building manager) | Runs the process, restarts it when it dies, starts it on boot | A restart policy (`--restart unless-stopped`) takes over restarting the process and starting it on boot (the Docker service must be set to start on boot). With one process per container, pm2 is not needed |
| Certificate (building ID card) | Certbot issues and renews it, nginx presents it | If nginx stays on the server, **nothing changes** |
| Logs | pm2 log files | `docker logs`. The default setting has no size limit, so the disk can fill up. Set a size limit |

- For a first step, **moving only the app into a container and leaving nginx and certificates on the server** changes the least.
- nginx can also move into a container. In that case the certificate files and the renewal process have to be connected to the container, which adds configuration.
- If you relied on pm2 cluster mode or zero-downtime reload, replacing a single container can cause a short interruption at the moment of the swap. Zero downtime needs a separate setup with two or more containers replaced in turn.

### 8. [Comparison] What Docker does not solve

| Common expectation | Reality |
| :--- | :--- |
| "It's in a container, so it's safe" | It is isolated, but it shares the kernel, so the isolation is not as strong as a VM. Unless the image or a run option sets a user, the process inside the container runs as root |
| "Docker gives me zero-downtime deploys" | Replacing a container can cause an interruption. Zero downtime is a separate setup |
| "Docker scales across many servers automatically" | `docker run` and Compose work on one server. Placing and scaling containers across servers is the job of an orchestration tool such as Docker Swarm or Kubernetes |
| "Once the image is built, I'm done" | Security patches in the base image only arrive when you rebuild. Unused images and volumes pile up and fill the disk |
| "Every project needs Docker" | If one app runs on one server with pm2 and there are no problems, the gain may be small |

**When Docker earns its place**

- You have several servers, or test and production have to match exactly
- One server runs several apps on different runtime versions
- You want to start dependencies like Redis or a database in one go during development (Compose)
- You move or rebuild servers often

Permission to run `docker` commands (the `docker` group) is effectively root on the server. Hand it out as carefully as an SSH key.

## In Practice

An example of moving one Next.js app into a container. **The files and commands below are examples that have not been run**, so try them on a real project before relying on them. Domains and registry addresses are replaced with `example`.

**1. Next.js config** — turn on standalone output, which collects only the files needed to run.

```js
// next.config.js
module.exports = {
  output: 'standalone',
}
```

**2. Dockerfile** — three stages: install dependencies, build, run.

```dockerfile
# Stage 1: install dependencies (reruns only when the package files change)
FROM node:24-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# Stage 2: build
FROM node:24-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# Stage 3: run (takes only the build output)
FROM node:24-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000
ENV HOSTNAME=0.0.0.0
COPY --from=builder /app/public ./public
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
```

- `HOSTNAME=0.0.0.0`: listen on all addresses inside the container (Deep Dive 4).
- `public` and `.next/static` are not part of the standalone output, so they are copied separately.
- `USER node`: run as a non-root user (Deep Dive 8).
- Match the Node version to the one your project uses.

**3. .dockerignore**

```text
node_modules
.next
.git
.env*
```

Because `.env*` is excluded, `NEXT_PUBLIC_` values kept in `.env.production` don't reach the image build. Pass the values the build needs with `--build-arg` and receive them with `ARG` in the builder stage of the Dockerfile.

**4. Build and run locally**

```bash
docker build -t web:1.4.2 .
docker run --rm -p 127.0.0.1:3000:3000 --env-file .env.local web:1.4.2
# check http://localhost:3000 in the browser

docker images web          # check the image size
docker history web:1.4.2   # check the size of each layer
```

**5. Run on the server (Compose)** — start the app and Redis together. nginx and certificates stay on the server.

```yaml
# compose.yaml
services:
  web:
    image: ghcr.io/example/web:1.4.2
    restart: unless-stopped
    ports:
      - "127.0.0.1:3000:3000"   # only nginx can reach it
    env_file: .env.production
    environment:
      REDIS_URL: redis://redis:6379   # the service name, not localhost
    depends_on:
      - redis
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    volumes:
      - redis-data:/data          # no published port

volumes:
  redis-data:
```

```nginx
# The nginx config stays the same. The target is just a port published by a container.
location / {
    proxy_pass http://127.0.0.1:3000;
}
```

**6. Deploy and roll back**

```bash
# Deploy: after changing the tag in compose.yaml to 1.4.3
docker compose pull web
docker compose up -d web

# Roll back: change the tag back to 1.4.2, then the same command
docker compose up -d web

# Check status
docker compose ps
docker compose logs -f web

# Clean up untagged (dangling) images
docker image prune
```

## Key Takeaways
- Docker makes **an image that bundles the runtime environment, not just the code,** the unit of deployment. The server stops being where you build and becomes where you pull and run.
- A container is not a small VM. It is **an isolated process**. It is light, but it shares the kernel, so its isolation is weaker than a VM's.
- In a Dockerfile, put **what changes least at the top**. The cache breaks from the changed line all the way down.
- `localhost` inside a container is the container itself. To receive traffic from outside, listen on `0.0.0.0` and publish the port. Between containers, use the service name.
- Ports published by Docker don't go through `ufw`. If a port doesn't need outside access, add `127.0.0.1:`.
- A container is something you remove and recreate at any time. **Data to keep goes in a volume, and values that differ per environment go in at run time.** Secrets don't go in the image.
- `NEXT_PUBLIC_` variables are fixed at build time, so they are the exception to "build once, run anywhere."
- With Docker, nginx and certificates can stay as they are. Moving only the app into a container is the smallest first step.

## Discussion
- For a single server running apps with pm2, does moving to Docker gain more than it costs? From what point (number of servers, apps, environments) does it start to pay off?
- When `NEXT_PUBLIC_` values differ per environment, which is better: building a separate image per environment, or changing the design to inject the value at run time?
- If zero-downtime deploys are needed, is running two containers and switching them in nginx enough, or does it take orchestration?
- To look at next: image vulnerability scanning, health checks, image build cache in CI, and the problems Kubernetes solves.

## Glossary
- **Image:** A read-only bundle of an app and its runtime environment.
- **Container:** An isolated process started from an image.
- **Dockerfile:** The file that lists how to build an image.
- **Layer:** The change made by a Dockerfile instruction that modifies the filesystem. The unit of caching.
- **Registry:** A storage service for pushing and pulling images.
- **Tag:** A name attached to an image version (`web:1.4.2`).
- **Multi-stage build:** Splitting the build stage from the run stage to make the final image small.
- **Publishing a port (`-p`):** Connecting a host port to a container port.
- **Volume:** Storage managed by Docker that remains after the container is removed.
- **Bind mount:** Attaching a host folder to a container as it is.
- **Docker Compose:** A tool that describes several containers in one file and starts them together.
- **namespace / cgroup:** Linux kernel features behind container isolation. One splits what a process can see, the other limits how much it can use.
- **Orchestration:** Placing, scaling, and recovering containers across several servers. Kubernetes is the best-known example.

## References
- [Docker — Packet filtering and firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/)
- [Docker — Optimize cache usage in builds](https://docs.docker.com/build/cache/optimize/)
- [Docker — Building best practices](https://docs.docker.com/build/building/best-practices/)
- [Docker — Multi-stage builds](https://docs.docker.com/build/building/multi-stage/)
- [Docker — Volumes](https://docs.docker.com/engine/storage/volumes/)
- [Docker — Networking in Compose](https://docs.docker.com/compose/how-tos/networking/)
- [Docker — Configure logging drivers](https://docs.docker.com/engine/logging/configure/)
- [Docker — JSON File logging driver](https://docs.docker.com/engine/logging/drivers/json-file/)
- [Docker — Linux post-installation steps](https://docs.docker.com/engine/install/linux-postinstall/)
- [Docker — Containerize a Next.js Application](https://docs.docker.com/guides/nextjs/containerize/)
- [Next.js — output (standalone)](https://nextjs.org/docs/app/api-reference/config/next-config-js/output)
- [Next.js — Self-hosting](https://nextjs.org/docs/app/guides/self-hosting)
- [Next.js — Environment variables](https://nextjs.org/docs/app/guides/environment-variables)
- [Next.js — with-docker example](https://github.com/vercel/next.js/tree/canary/examples/with-docker)

---
🔗 Related: [Part 1 — How My Code Reaches an https:// URL](./20261104_web_deployment_part1_from_code_to_url.md) · [Part 2 — Safer Requests, Automated Deploys](./20261112_web_deployment_part2_cloudflare_tunnel_and_cicd.md) · [Inside the Server: Ports, localhost, and Redis](./20261125_inside_the_server_ports_localhost_redis.md) · [Certificates and HTTPS: What the Padlock Actually Proves](./20261209_certificates_and_https.md)
