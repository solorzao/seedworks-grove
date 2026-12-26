#!/bin/bash
# For Seedworks Grove: the .NET 10 SDK, Godot 4.8.0 (.NET build), and small packages to look at a game in a window.
# A step that fails says so and never keeps a session from starting: the checks then say what is missing.
export DEBIAN_FRONTEND=noninteractive
apt-get update -q || echo "SETUP: the list of packages could not be renewed"
apt-get install -y -q --no-install-recommends dotnet-sdk-10.0 mesa-vulkan-drivers xdotool openbox wmctrl \
  || echo "SETUP: the packages could not be installed"

name=Godot_v4.8-stable_mono_linux_x86_64
sum=1f1c74707951bb597000bdeaabf5b2ce3df30db558abb5c6a8acd626893bd2cce17b53bca544e1f5ef7431e24670195220e77c236cf4c6eb84e07b0dd337ca6c
if [ ! -d "/opt/godot/$name" ]; then
  zip=$(mktemp)
  if curl -fsSL -o "$zip" "https://github.com/godotengine/godot-builds/releases/download/4.8-stable/$name.zip" \
    && echo "$sum  $zip" | sha512sum -c --quiet; then
    mkdir -p /opt/godot && unzip -q "$zip" -d /opt/godot
  else
    echo "SETUP: Godot could not be downloaded, or it is not the file we know"
  fi
  rm -f "$zip"
fi
program=$name/Godot_v4.8-stable_mono_linux.x86_64
[ -f "/opt/godot/$program" ] && echo "$program" > /opt/godot/godot.txt  # here the studio's tools look for it
exit 0
