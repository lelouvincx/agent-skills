# GitHub authentication

- Follow the repository's approved identity and publisher. An explicit token request does not bypass its publisher restrictions.
- Use `GH_TOKEN_BOT` when Chinh explicitly requests the bot token, or `GH_TOKEN_WORK` when Chinh explicitly requests the work token. Otherwise, use the profile selected by the global instructions.
- Resolve token references at execution time from `~/.credentials/github.env`; pass tokens only through the command environment. Keep tokens out of output, files and command arguments.
- In orbs, Chinh authorizes using an already-injected GitHub token when the default connected account lacks repository write access, without asking again. Match the token identity to the repository's authentication rules and use its approved publisher. This authorizes authentication, not unrequested writes or changes to publisher policy; obey any later explicit restriction.
