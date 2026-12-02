# Project 2 Bulletin Board

Daniel Brill  
Dylan Martz

## Overview

This project is a console bulletin board with a Java TCP server and a Python TCP client. The server supports a public board and five private group boards: `general`, `sports`, `study`, `gaming`, and `tech`.

## Requirements

- JDK 17 or newer
- Python 3.10 or newer

## Run the server

Open a terminal in this directory, which contains `src/server/`.

### Windows (PowerShell)

```powershell
New-Item -ItemType Directory -Force build\server | Out-Null
javac -d build\server src\server\*.java
java -cp build\server server.BulletinServer --port 5000
```

### Windows (Command Prompt)

```bat
if not exist build\server mkdir build\server
javac -d build\server src\server\*.java
java -cp build\server server.BulletinServer --port 5000
```

### macOS and Linux

```bash
mkdir -p build/server
javac -d build/server src/server/*.java
java -cp build/server server.BulletinServer --port 5000
```

The server uses port `5000` by default. The port can be changed by replacing `5000` with another non-system port in the Java command.

Stop the server with `Ctrl+C`.

## Run the client

With a server already running, open a second terminal in this directory.

### Windows (PowerShell / Command Prompt)

```powershell
python src\client\bulletin_client.py
```

### macOS and Linux

```bash
python3 src/client/bulletin_client.py
```

> **Note:** Use `py` instead of `python` on Windows if `python` is not on your PATH.

The client prompts for a username after connecting. It can handle a multitude of commands, as seen in the next section.

## Client commands

```text
%connect <host> [port]
%join
%post "<subject>" <content>
%users
%leave
%message <message-id>
%groups
%groupjoin <group-id-or-name>
%grouppost <group-id-or-name> "<subject>" <content>
%groupusers <group-id-or-name>
%groupleave <group-id-or-name>
%groupmessage <group-id-or-name> <message-id>
%exit
```

Quote a multi-word subject so it is distinct from the message content. The content can contain multiple words without quotes.

### Example session

```text
> %connect localhost 5000
Enter username: alice
[info] Connected to localhost:5000 as 'alice'
  Available Private Groups
   1. general
   2. sports
   3. study
   4. gaming
   5. tech

> %join
------------------------------------------------------------
  Joined 'public'
------------------------------------------------------------
  Members: alice

> %post "Greetings from Alice" Hello from alice!
[posted] board='public' id=1 subject='Greetings from Alice' at 11/20/2026, 09:00 AM EST

> %groups
------------------------------------------------------------
  Available Private Groups
------------------------------------------------------------
   1. general
   2. sports
   3. study
   4. gaming
   5. tech

> %groupjoin general
------------------------------------------------------------
  Joined 'general'
------------------------------------------------------------
  Members: alice

> %grouppost general "Project news" Big update today
[posted] board='general' id=2 subject='Project news' at 11/20/2026, 09:01 AM EST

> %exit
[info] Disconnected from server
```

## Major issue and resolution

**Live notifications interrupted command entry:** Printing an event directly while a user was typing could leave the prompt above the notification and make the in-progress command difficult to follow. The client now queues events for the terminal-owning input loop. Its cross-platform line editor prints each notification above the prompt and redraws the user's partially typed command, so notifications remain immediate without losing input.
