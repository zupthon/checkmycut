# Contributing

Reports of missed mistakes and false alarms are as useful as code.

```
git clone https://github.com/zupthon/checkmycut
cd checkmycut
pip install -e ".[dev]"
pytest
```

The tests need FFmpeg. They do not need the speech model.

**A new check should**
- catch a mistake that really happened in an edit (say which, in the pull request),
- come with a test that plants that mistake in a small made-up video, and one that shows a good video stays quiet,
- be an `error` only if it is almost never meant that way. Otherwise make it a `look`.

Please do not put real client footage in issues or tests.
