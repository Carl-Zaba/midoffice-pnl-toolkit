# Git + GitHub cheat sheet (for this repo)

A reference for publishing this project and for the everyday loop afterward.
Run these in Terminal. Lines starting with `#` are explanations, don't type them.

## The mental model (read once)
- **Git** = the version-control tool on your laptop. It tracks snapshots of your files.
- **GitHub** = a website that hosts a copy of your git project so others can see it.
- **commit** = one saved snapshot, with a message describing the change.
- **branch** = a parallel line of work. The default one is `main`.
- **remote** = a linked copy living elsewhere (GitHub). The default remote is named `origin`.
- **push** = upload your commits from the laptop to the remote. **pull** = download.

The flow is always: edit files -> `add` -> `commit` (save locally) -> `push` (send to GitHub).

---

## One-time setup

```bash
# Tell git who you are (shows up on your commits). Use your GitHub email.
git config --global user.name "Carl Zaba"
git config --global user.email "your-github-email@example.com"

# Install GitHub's CLI, which handles login cleanly (needs Homebrew).
brew install gh

# Log in to GitHub from the terminal. Pick: GitHub.com -> HTTPS -> login with browser.
gh auth login
```

If you don't have Homebrew, see "Alternative without gh" at the bottom.

---

## Publish THIS project (do this once)

```bash
# 1. Go into the project folder (drag the folder onto the Terminal icon to get the path,
#    or type cd and the path). Adjust if you moved it.
cd ~/Library/Mobile\ Documents/com~apple~CloudDocs/Career/Trading/Saragossa/midoffice-pnl-toolkit

# 2. Start tracking this folder with git.
git init

# 3. Name the default branch "main".
git branch -M main

# 4. Stage every file for the first snapshot. The "." means "everything here".
#    (.gitignore already excludes the generated output/ and caches.)
git add .

# 5. Save the snapshot with a message.
git commit -m "Initial commit: middle-office PnL & valuation toolkit"

# 6. Create the GitHub repo AND push in one step. This makes it public.
gh repo create midoffice-pnl-toolkit --public --source=. --remote=origin --push
```

Done. Your code is at: https://github.com/Carl-Zaba/midoffice-pnl-toolkit

---

## The everyday loop (every time you change something)

```bash
git status                 # see what changed
git add .                  # stage all changes
git commit -m "Explain what you changed"
git push                   # send to GitHub
```

That is 90% of what you will ever do.

---

## Working on a branch (good habit for bigger changes)

```bash
git checkout -b add-greeks   # make and switch to a new branch
# ...edit files...
git add .
git commit -m "Add option greeks to valuation"
git push -u origin add-greeks   # push the branch the first time
# Then open a Pull Request on github.com to merge it into main.
```

`git checkout main` switches back. `git pull` updates main after a merge.

---

## Useful checks

```bash
git log --oneline      # list your commits
git remote -v          # show where origin points
git diff               # see unstaged changes line by line
```

---

## Alternative without gh (pure git + browser)

```bash
# 1. On github.com click + -> New repository. Name it midoffice-pnl-toolkit.
#    Do NOT add a README or .gitignore (you already have them). Create it.
# 2. Back in Terminal, after git init / add / commit from above:
git remote add origin https://github.com/Carl-Zaba/midoffice-pnl-toolkit.git
git push -u origin main
# When prompted for a password, paste a Personal Access Token, not your account password.
# Make one at: github.com -> Settings -> Developer settings -> Personal access tokens.
```

---

## If something looks scary
Git almost never deletes your work. If a command errors, read the message (it usually
suggests the fix), and don't force anything with `--force` until you know why. You can
always ask me to translate an error message.
