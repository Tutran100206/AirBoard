# Run AirBoard with Docker

Build the Linux x64 desktop image from the repository. The first build downloads
the pinned Python wheels and the verified local hand model.

```sh
git clone https://github.com/Tutran100206/AirBoard.git
cd AirBoard
docker build --platform linux/amd64 -t airboard .
```

## Linux desktop

Run this from an X11 session or a desktop with XWayland. The container uses the
current display socket and Xauthority file. It runs as UID 1000. The
`airboard-data` volume holds settings and saved projects. Save boards under
`/opt/airboard/local-data/boards` to keep them between runs.

```sh
docker run --rm --init --network none --hostname "$(hostname)" -e DISPLAY \
  --mount type=bind,src=/tmp/.X11-unix,dst=/tmp/.X11-unix,readonly \
  --mount "type=bind,src=${XAUTHORITY:-$HOME/.Xauthority},dst=/tmp/airboard-xauth,readonly" \
  -e XAUTHORITY=/tmp/airboard-xauth \
  --mount source=airboard-data,target=/opt/airboard/local-data airboard
```

To use a Linux camera at `/dev/video0`, add the following options before the
final image name, then choose **Camera preview → Start camera**.

```sh
--device /dev/video0:/dev/video0 --group-add "$(stat -c '%g' /dev/video0)"
```

## Windows with WSLg

For mouse and keyboard use, run the Linux container from a WSL2 distribution
with WSLg and a Docker engine that can see its X11 socket.

```sh
docker run --rm --init --network none -e DISPLAY \
  --mount type=bind,src=/tmp/.X11-unix,dst=/tmp/.X11-unix,readonly \
  --mount source=airboard-data,target=/opt/airboard/local-data airboard
```

Use the native [Windows setup](../README.md#run-from-github) for a Windows
webcam. In the container, the webcam option requires a V4L2 device visible to
the Linux Docker engine. Physical webcam passthrough in Docker remains untested.
[Microsoft WSLg container examples](https://github.com/microsoft/wslg/blob/main/samples/container/Containers.md)

## Automated smoke checks

GitHub Actions builds the image, starts the Qt board through X11, checks for
OpenCV V4L2 support, and runs the local CPU model on a generated frame. Both
runtime checks disable networking and require no camera.

```sh
docker run --rm --network none -e QT_QPA_PLATFORM=offscreen airboard --smoke-test
```
