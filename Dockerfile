FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    QT_X11_NO_MITSHM=1 \
    HOME=/home/airboard

RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core libdbus-1-3 libegl1 libfontconfig1 libfreetype6 \
    libgl1 libgles2 libglib2.0-0 libgomp1 libopengl0 \
    libsm6 libx11-xcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-shm0 libxcb-sync1 \
    libxcb-util1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 \
    libxext6 libxfixes3 libxi6 libxkbcommon-x11-0 libxrender1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 airboard \
    && useradd --uid 1000 --gid airboard --create-home airboard

WORKDIR /opt/airboard
COPY requirements/docker-linux-x64.lock /tmp/airboard-requirements.lock
RUN python -m pip install --require-hashes --only-binary=:all: -r /tmp/airboard-requirements.lock

COPY LICENSE README.md pyproject.toml ./
COPY src/ ./src/
COPY scripts/prepare_model.py ./scripts/prepare_model.py
RUN python -m pip install --no-deps --no-build-isolation . \
    && python -m pip check \
    && python scripts/prepare_model.py \
    && chmod 0444 assets/models/hand_landmarker.task \
    && install -d -o airboard -g airboard logs local-data local-data/boards

USER airboard
ENTRYPOINT ["python", "-m", "airboard"]
