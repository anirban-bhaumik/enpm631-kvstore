# AI Prompts – ENPM631 Course Project

Tool: Claude (Anthropic), in a claude.ai Project for ENPM631. See the AI usage section of [README.md](README.md).

My main prompts, in order, lightly edited for length. Screenshots I pasted for review are noted in brackets.

## Final Project – Helm chart, CPU loop and HPA

1. The professor uploaded the final step of the project homework series. *(attached: Final Project PDF)*
2. The professor covered Horizontal and Vertical Pod Autoscaling (HPA and VPA) and used HPA with fake work for the CPU loop. The presentation is in class tomorrow.
3. For tomorrow's presentation I will run the fake work in class and demonstrate it.
4. *(screenshots for review: Helm and metrics-server install, image build and load, helm lint/package/install, HPA scaling up and down, client logs)*

## Week 12 – Stateless server on Kubernetes

1. The next steps for the project homework is here. *(attached: Week 12 Homework PDF)*
2. The professor has added that the CPU loop is not needed.
3. I want to run the Week 11 image as test Pod. *(screenshots: ErrImageNeverPull, image load, NodePort test)*
4. The Week 11 containers (kvserver, alice and bob) were visible through Docker commands (eg. docker ps). However, the Week 12 kind node (desktop-control-plane) is not visible to docker ps. Why is this so?
5. Can you explain the difference between the Week 12 application containers (the  kvserver Pods and Redis) and the kind node (desktop-control-plane)?
6. Can you explain the different levels: Docker Desktop VM, Docker Engine, Docker Engine's image store, the desktop-control-plane (kind node), and the kvserver and redis Pods?

## Week 11 – TCP server, client, Docker Compose

1. I want to use this thread for my course project. The project builds up in the form of a series of three consecutive homework assignments, provided in three consecutive weeks.
2. You can read the instructions for the 1st week assignment provided by the professor. I am attaching the PDF. *(attached: Week 11 Homework PDF)*
3. A few baselines I wanted to discuss with you: 1. I plan to share the GitHub repo URL. 2. I want to keep a log of my prompts that I give you, in a separate file, that I can then submit along with the README. 3. I want to share a few screenshots for evidence (Shell demo and Container demo), in a folder. I want to submit the evidences in the repo itself and mention the same in the README. 4. I want to submit the server.py, client.py, Dockerfile and compose.yaml to the repo, and name them clearly in the README.
4. The professor mentioned in the class to keep a simple architecture with 1 server and 2 clients. Why are we repeating instructions that clearly say that "containerize one image (or two) with a pinned tag"?
5. Before I proceed, I renamed yourname to 'bhaumik' matching my umd email. Then deleted demo folder, and ran everything again. Check all screenshots. *(screenshots: shell demo)*
