# Discord New Year Wish Bot

A Discord bot for sending anonymous New Year wishes (**Wish System**)
and generating annual server statistics (**Server Wrapped GIF**) from
Dyno / Carl-bot log channels.

All configuration and features are managed through **Discord slash
commands**, with no web dashboard required.

## Features

### Wish System

-   `/wish receiver:@user message:"..."` --- Members can send anonymous
    wishes to other members.
    -   Prevents sending a wish to yourself or to a bot.
    -   Maximum message length: 300 characters.
    -   No limit on the number of wishes a member can send.
-   `/wishstatus` --- Members can check the status of wishes they have
    submitted.
-   `/wishlist [status]` --- Admins and the owner can view submitted
    wishes, optionally filtered by:
    -   `all`
    -   `pending`
    -   `approved`
    -   `rejected`
    -   `sent`
    -   `failed`
-   `/admininfo` --- Admins and the owner can view active channels,
    admin roles, the event schedule, and a summary of wish counts.
-   **Approval channel** with persistent **Approve** / **Reject**
    buttons that continue to work after the bot restarts.
-   **Silent rejection** --- Senders are not notified when their wishes
    are rejected.
-   **Automatic scheduler** (using the `Asia/Jakarta` / WIB time zone):
    -   Randomizes the order of approved wishes.
    -   Sends each wish through DM, one at a time, with a 1.5-second
        delay between messages.
    -   Sends a final delivery report to the configured report channel.
-   `/forcesend` --- Manually triggers the sending process for testing
    before the event date.

### Owner Configuration Commands

These commands are restricted to the user specified by `OWNER_USER_ID`.

-   `/config set_approval_channel`
-   `/config set_report_channel`
-   `/config set_admin_role`
-   `/config set_admin_user`
-   `/config set_event_time` --- Sets the event time using the
    `YYYY-MM-DD HH:MM:SS` format in WIB.
-   `/config set_scrape_channels`
-   `/config show`

### Server Wrapped

These commands are restricted to the user specified by `OWNER_USER_ID`.

-   `/scrape run [limit]` --- Scans the message history of Dyno and
    Carl-bot log channels, then saves the collected data to
    `data/scraped_stats.json`.
-   `/wrapped generate [channel] [year]` --- Renders statistical slides
    using `Pillow`, combines them into a GIF using `imageio`, and posts
    the result to the specified channel.

## Local Setup

1.  Install the dependencies:

    ``` powershell
    pip install -r requirements.txt
    ```

2.  Copy `.env.example` to `.env` and configure the following
    environment variables:

    -   `DISCORD_BOT_TOKEN`
    -   `OWNER_USER_ID`
    -   `GUILD_ID` (optional) --- Use this to sync slash commands
        instantly while testing in a specific server.

3.  In the [Discord Developer
    Portal](https://discord.com/developers/applications), open the
    **Bot** tab and enable:

    -   **Server Members Intent**
    -   **Message Content Intent**

4.  Start the bot:

    ``` powershell
    python bot.py
    ```

5.  In Discord, configure the channels and event schedule using the
    `/config` commands.

## Deployment on Bot-hosting.net

1.  Compress the project folder into a ZIP file. Do not include `.env`
    or `.venv`.

2.  Upload the ZIP file in the **Files** tab and extract it.

3.  Set the following environment variables in the **Variables** tab:

    -   `DISCORD_BOT_TOKEN`
    -   `OWNER_USER_ID`

4.  Make sure the entry file is set to `bot.py`, then click **Start**.

5.  Once the bot is online, run the following commands in Discord to
    configure it:

    -   `/config set_approval_channel`
    -   `/config set_report_channel`
    -   `/config set_admin_role` or `/config set_admin_user`
    -   `/config set_event_time`

## Project Structure

``` text
discord-wish-bot/
├── bot.py
├── config.py
├── commands/
│   ├── wish.py
│   ├── owner_config.py
│   └── wrapped.py
├── approval/
│   └── handler.py
├── scheduler/
│   └── sender.py
├── scraping/
│   └── parser.py
├── wrapped/
│   └── generator.py
├── storage/
│   └── db.py
├── data/
├── .env.example
└── requirements.txt
```
