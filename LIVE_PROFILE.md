# Live GitHub profile

Open [Actions](https://github.com/Delyassss/Delyassss/actions), select the workflow and choose **Run workflow** on **main**.

| Workflow | Schedule | What it updates |
| --- | --- | --- |
| Profile cat | Hourly at minute 17 | Selects a banner. The cat wakes at 07:00 and sleeps at 22:00 in Africa/Casablanca. For a manual run, choose **auto**, **awake**, or **asleep**. |
| Profile activity | Daily at 04:47 UTC | Refreshes the 12-month contribution grid, three recently pushed public repos, and the Now line. |
| Profile media | Daily at 05:11 UTC | Refreshes the row-strategy contribution GIF and Paper stats card on `profile-media`. |

New workflow files must be merged to the default branch before **Run workflow** is available. On a same-repository pull request, the read-only checks generate the files and allow manual reruns from the workflow run page. The publish jobs run on `main` after merge. They commit only file changes, using the default `GITHUB_TOKEN`.

## Editing the profile

- Edit `now.json` to change the Now line. Its `building` and `studying` strings accept short Markdown phrases. An empty string omits that item. Then run **Profile activity**, or wait for the daily run.
- Edit the fixed wording and project links in the README outside the `recent` and `now` marker pairs. The activity image uses descriptive alt text without counts.
- Edit the source poses in `assets/cat/`. The cat workflow copies the selected pose into `assets/workbench-cat.svg`.
- The contribution SVG queries daily counts without repository names. The recent section uses GitHub's public repository listing and skips forks and the profile repo. Media generation uses read-only access. Its separate publisher writes only to `profile-media`.

## Rollback

Disable the relevant workflow from its menu in **Actions**, then cancel or wait for any running publish job. Revert a generated commit on the affected branch to undo its update. For a full rollback, disable all three workflows and restore the displayed profile files from `be7cd57`, the commit before this upgrade.

```bash
git restore --source=be7cd57 -- README.md assets/workbench-cat.svg assets/activity-instrument.svg
git add -- README.md assets/workbench-cat.svg assets/activity-instrument.svg
git commit -m "Restore the static GitHub profile"
```

Submit that rollback on a new branch and pull request if you want to review it before merging. Once the original README is restored, it no longer references `profile-media`.
