# The C++ compiler. Build it with:
# docker build -t code-judge-cpp - < images/cpp.Dockerfile
FROM debian:trixie-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ \
    && rm -rf /var/lib/apt/lists/*
# Nearly everyone includes this huge header. Prepared once here, it no longer
# takes seconds of every compilation. The options must match languages.py.
RUN g++ -std=c++20 -O2 -x c++-header "$(find /usr/include -path '*bits/stdc++.h')"
