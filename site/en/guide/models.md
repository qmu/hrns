# Connecting a model

In Full, enter `/login` in the terminal interface to choose a connection. Return to the terminal after authentication to check the connection and selected model. For ordinary interactive and one-shot runs, hrns starts a local inference broker when needed.

## Choose a connection

| Connection | Setup |
| --- | --- |
| ChatGPT account | Select OpenAI in `/login` and sign in using the browser. You can also authenticate the default connection with `hrns control login`. |
| Anthropic Messages API | Run `hrns control login-anthropic` to store the API key in the parent's authentication store, then select that connection and an available Claude model. |
| Claude Code | Install the `claude` CLI and select a Claude account in `/login`. Each conversation uses a CLI process and its own client's sign-in. |
| Chat Completions-compatible API | With an HTTP-enabled build, set `HRNS_BASE_URL` and `HRNS_MODEL`. For authenticated requests, use HTTPS and point `HRNS_API_KEY_FILE` to a key file outside the workspace. |

For a local server that requires no authentication, use an HTTP URL with a literal loopback address. Replace the model name below with one your server offers.

```sh
HRNS_BASE_URL=http://127.0.0.1:8080/v1 HRNS_MODEL=my-local-model \
  hrns --root . --read-only -p "Explain the structure of this project"
```

## Select a model and reasoning effort

In both the terminal and the Web UI, `/model` asks for a connection, then a model available on it, then a reasoning effort. In the terminal, `Esc` returns to the previous choice. Neither the connection nor the model changes until you choose the effort. When a parent or the configuration fixes the connection, or none is saved, the picker starts at the models. Gemini is listed when its API key is saved and a connection that can carry it, such as ChatGPT, exists. You can also type both directly, as in `/model NAME:high`. On the command line, use `--model NAME --effort high`. Available models and effort levels depend on your provider and account. The provider checks access to a suggested model when you send a request.

## Switch accounts

Open `/accounts` to select a saved connection or renew an expired sign-in. Use `/login` to add another ChatGPT account. In a headless Full run, pass `--connection ID` alongside `-p` to use a particular saved connection. See [Security](./security) for what gets sent to the model.

## When a connection stops

If the Full TUI reports an expired sign-in or usage limit, check the selected connection and model. Reconnect from `/accounts` if needed. A follow-up instruction uses the current connection in the same conversation. If the broker stopped admitting requests because usage is unresolved, check the [stop reason](/guide/headless#when-a-run-stops-early) before retrying.

For long responses, use `HRNS_BROKER_TOTAL_TIMEOUT_SECS` (1–1,800 seconds) to set a total request deadline on the automatic broker. When starting the broker yourself with `hrns control serve`, use `--total-timeout`.
