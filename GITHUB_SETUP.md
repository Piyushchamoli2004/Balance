# 🚀 GitHub Setup Guide

## Step 1: Install Git

### Download & Install Git for Windows
1. Go to: https://git-scm.com/download/win
2. Download the installer
3. Run installer with default settings
4. Restart VS Code/Terminal after installation

## Step 2: Configure Git

Open PowerShell and run:
```bash
git config --global user.name "Your Name"
git config --global user.email "your.email@example.com"
```

## Step 3: Initialize Repository

```bash
cd a:\Balance
git init
git add .
git commit -m "Initial commit: Balance Green Credit System"
```

## Step 4: Create GitHub Repository

1. Go to: https://github.com/new
2. Repository name: `balance`
3. Description: "Blockchain-Based Green Credit System"
4. Choose: **Public** (or Private)
5. **DO NOT** initialize with README (we already have one)
6. Click "Create repository"

## Step 5: Push to GitHub

GitHub will show you commands like this:

```bash
git remote add origin https://github.com/YOUR_USERNAME/balance.git
git branch -M main
git push -u origin main
```

Replace `YOUR_USERNAME` with your actual GitHub username and run these commands.

## Step 6: Verify

Visit: `https://github.com/YOUR_USERNAME/balance`

Your code should be live! 🎉

---

## Quick Commands Reference

```bash
# Check status
git status

# Add files
git add .

# Commit changes
git commit -m "Your message"

# Push to GitHub
git push

# Pull latest changes
git pull
```

## Troubleshooting

### "git not recognized"
- Install Git from https://git-scm.com/download/win
- Restart terminal

### Authentication issues
- Use Personal Access Token instead of password
- Create at: https://github.com/settings/tokens

### Permission denied
```bash
git remote set-url origin https://YOUR_USERNAME@github.com/YOUR_USERNAME/balance.git
```
