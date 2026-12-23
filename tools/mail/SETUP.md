# Mail tool setup (one time, about 15 minutes)

This connects your Gmail address to Claude's `mail` tool. You'll make a private Google Cloud "app" that only you use, download its client file, and then sign your account in once. Other Google accounts, such as a work one, can be added afterwards (section 5).

Google renames console pages often. The names below match the console as of late 2026, and the section at the end covers where it may look different.

Run every command below from the repo root (the folder with `setup.ps1`).

## 1. Create a project and turn on the Gmail API

1. Go to https://console.cloud.google.com and sign in with your Gmail address. Use a personal account, because a school or work account may not be allowed to create projects.
2. If a terms-of-service box appears, tick it and click **Agree and continue**.
3. Open https://console.cloud.google.com/projectcreate.
   - Project name: `Signal mail`.
   - Location: leave it as **No organization**.
   - Click **Create**.
4. Wait for the "Creating project" notification (bell icon, top right). Check that the project picker at the top left says **Signal mail**. If it doesn't, click it and pick Signal mail.
5. Open https://console.cloud.google.com/apis/library/gmail.googleapis.com, or go to ☰ menu → **APIs & Services** → **Library**, search for "Gmail API" and click it. Click **Enable**.

## 2. Set up the consent screen ("Google Auth Platform")

1. Go to ☰ → **APIs & Services** → **OAuth consent screen**, or open https://console.cloud.google.com/auth/overview. You'll land on **Google Auth Platform**. Click **Get started**.
2. Fill in the wizard:
   - **App information**: App name `Signal mail`, and User support email your Gmail address. Click **Next**.
   - **Audience**: choose **External**. Click **Next**.
   - **Contact information**: your Gmail address. Click **Next**.
   - **Finish**: tick "I agree to the Google API Services: User Data Policy", click **Continue**, then click **Create**.
3. In the left menu click **Audience**, or open https://console.cloud.google.com/auth/audience.
   - Under **Test users** click **+ Add users**, add your Gmail address (and any other account you plan to add in section 5), and click **Save**.
   - If **Publish app** is greyed out ("complete your configuration on the Branding page"), open https://console.cloud.google.com/auth/branding, fill in **Application home page**, **Application privacy policy link** and an **Authorized domain** matching both, then click **Save**. Any public page works for the links, e.g. your repo's page and its mail README, with authorized domain `github.com`.
   - Under **Publishing status** (it says "Testing") click **Publish app**, then **Confirm**. The status should now say **In production**.
   - Sign-ins made while the app was "Testing" keep their 7-day expiry even after you publish. Re-run `mail add <alias>` once for every account already signed in.
   - While the app is "Testing", Google expires every sign-in after 7 days and you'd have to re-run `mail add` each week. In production, sign-ins last until you revoke them.
   - Don't submit the app for verification. You're its only user, and the warning described in step 4 is how Google handles unverified personal apps.
4. Optional: in the left menu click **Data Access** → **Add or remove scopes**. Under "Manually add scopes", paste the line below, click **Add to table**, **Update**, then **Save**:
   ```
   https://www.googleapis.com/auth/gmail.readonly,https://www.googleapis.com/auth/gmail.compose
   ```
   The tool asks for exactly these two scopes when it signs in, so it works without this step. Listing them here only makes the console show what the app uses. If the console then asks you to verify the app, ignore it.

## 3. Create the Desktop client and download it

1. In the left menu click **Clients**, or open https://console.cloud.google.com/auth/clients. Click **+ Create client**.
2. Application type: **Desktop app**. Name: `Signal mail desktop`. Click **Create**.
3. In the "OAuth client created" box, click **Download JSON**. Do it now: Google may only let you download the client secret at this moment. If you miss it, open the client, add a new secret, and download again.
4. Move the file into place. In PowerShell, from the repo root:
   ```powershell
   New-Item -ItemType Directory -Force tools\mail\.state
   Move-Item $HOME\Downloads\client_secret_*.json tools\mail\.state\google_client.json
   ```

   On Linux, from the repo root:

   ```
   mkdir -p tools/mail/.state
   mv ~/Downloads/client_secret_*.json tools/mail/.state/google_client.json
   ```
5. Check it:
   ```
   uv run --project tools/mail mail setup
   ```
   The last line should say `OAuth client file: OK (Desktop app client, ...)`.

`tools/mail/.state/` is gitignored, so the client file and the saved sign-ins never reach git.

## 4. Sign in

Run this with your Gmail address in place of `you@gmail.com`:

```
uv run --project tools/mail mail add personal --email you@gmail.com
```

It opens a browser tab and waits up to 5 minutes. The first sign-in on a new Linux desktop may ask for a password for a new keyring.

1. **Choose an account**: the right one is pre-selected. If the browser is signed in to a different account, pick or add the right one. If the account you sign in with doesn't match `--email`, the tool saves nothing and tells you.
2. **"Google hasn't verified this app"**: this is expected, because the app is yours and unverified. Click **Advanced** (small link, bottom left), then **Go to Signal mail (unsafe)**. "Unsafe" here only means Google hasn't reviewed it.
3. **"Signal mail wants access to your Google Account"**: tick **both** boxes (or **Select all**):
   - read your email
   - manage drafts and send email

   Then click **Continue**. If you leave a box unticked, the tool stops and asks you to run it again.
4. The tab says "Signed in to the Signal mail tool", and the terminal prints `Saved 'personal' (you@gmail.com).`

The digest email goes to this address too: setup's "Your Gmail address" step saves it in `tools/mail/.state/owner-address.txt` (gitignored). To set or change it yourself, run `uv run --project tools/mail mail owner-address you@gmail.com`.

Then check it:

```
uv run --project tools/mail mail accounts
```

It should say `ok`. If an account ever says `needs re-auth`, run its `mail add` line again.

To disconnect an account later, run `mail remove <alias>` and also revoke "Signal mail" at https://myaccount.google.com/permissions.

## 5. More accounts (optional)

Each extra Google account gets its own alias. Add it as a test user first (step 2.3), then sign it in the same way, for example:

```
uv run --project tools/mail mail add work --email you@work.example.com
```

## 6. If a work or school account says "Access blocked"

Schools and companies that run Google Workspace decide whether outside apps may read their mail. If `mail add` for such an account ends in a page saying "Access blocked: Signal mail is not approved by ...", "This app is blocked", or `Error 400: admin_policy_enforced`, nothing on your side can fix it. You have two options:

- **Forward that mail to your Gmail address** (the simplest fallback):
  1. In that account's Gmail, go to ⚙ → **See all settings** → **Forwarding and POP/IMAP** → **Add a forwarding address**, and enter your Gmail address.
  2. Confirm with the code Google emails to that address.
  3. Choose **Forward a copy of incoming mail** and **Save Changes**.

  Claude then reads it there, for example `mail_search personal "to:you@work.example.com"`. Some organisations also turn off forwarding. If the option is missing, that's why. Replies drafted this way come from your Gmail account, not the blocked one.
- **Ask the IT admins** to allow the app by its client ID. It's the `client_id` value in `google_client.json`, which isn't secret.

## 7. Optional: settings

Nothing else is needed. To change a default, run `setup config mail` (or copy `tools/mail/mail.example.toml` to `tools/mail/.state/mail.toml` and edit it). It holds the send dialog switch, the folders attachments may come from (`[uploads] roots`, default the repo's `life/` folder, and you can add the folders holding files you want Claude to attach, such as `C:\Users\you\Documents`), where received attachments are saved (`[downloads] folder`, default `tools/mail/.downloads/`), the size caps and the allowed attachment types. Restart Claude Code afterwards so the `mail` server reads it.

## Where the console may differ (unverified)

These points weren't checked against the live console:

- **Page names.** Older consoles call "Google Auth Platform" the **OAuth consent screen** (with a 4-page form) and call **Clients** "Credentials → Create credentials → OAuth client ID". The choices are the same: External, test users, Publish app, Desktop app.
- **Download timing.** The download-only-at-creation rule for client secrets started rolling out in 2025. Your console may still let you download later.
- **Restricted scopes.** `gmail.readonly` and `gmail.compose` are "restricted". Google lets an unverified app in production use them behind the warning screen, with a lifetime cap of 100 users. If the consent page refuses outright instead of showing **Advanced**, the policy has changed. Switch **Publish app** back to Testing. That keeps working, but you'd re-run `mail add` weekly.
- **School and work accounts.** Whether one blocks the app depends on its admin settings.
