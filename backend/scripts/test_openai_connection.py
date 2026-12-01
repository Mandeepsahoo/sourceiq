"""Verify that the configured OpenAI Responses API model is reachable."""

import sys

from openai import APIConnectionError, APIStatusError, OpenAI

from app.config import Settings


def main() -> int:
    settings = Settings()
    if not settings.openai_api_key:
        print("OPENAI_API_KEY is missing. Add it to the repository-root .env file.")
        return 2
    if not settings.openai_model:
        print("OPENAI_MODEL is missing. Set it to a model available to your account.")
        return 2

    client = OpenAI(api_key=settings.openai_api_key.get_secret_value())
    try:
        response = client.responses.create(
            model=settings.openai_model,
            input="Reply with exactly: SourceIQ API connection successful.",
            max_output_tokens=40,
        )
    except APIStatusError as error:
        print(
            f"OpenAI rejected the request (HTTP {error.status_code}, "
            f"code={error.code or 'unknown'}). Check the API key, account access, "
            "model availability, and API billing."
        )
        return 1
    except APIConnectionError as error:
        print(f"Could not connect to OpenAI: {error.__class__.__name__}. Check network access.")
        return 1

    text = response.output_text.strip()
    if not text:
        print(f"The API returned a response ({response.id}) without output text.")
        return 1
    print(f"OpenAI Responses API is reachable.")
    print(f"Model: {settings.openai_model}")
    print(f"Response ID: {response.id}")
    print(f"Response: {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
