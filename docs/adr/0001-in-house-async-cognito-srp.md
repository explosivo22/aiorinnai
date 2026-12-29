# In-house async Cognito SRP instead of boto3/pycognito

The Rinnai app signs in with Cognito `USER_SRP_AUTH`. pycognito and boto3 only offer this through blocking calls, which Home Assistant's async-dependency and inject-websession rules forbid, and no maintained async library exists. So the library does SRP itself, over the caller's aiohttp session, as plain JSON calls to `cognito-idp.us-east-1.amazonaws.com` (`InitiateAuth`, `RespondToAuthChallenge`, refresh). It reproduces exactly what the app's Amplify client sends, including `SECRET_HASH`, and is checked against fixed SRP test values. boto3, botocore, pycognito and requests are no longer dependencies.

## Considered Options

- **Keep pycognito in a worker thread** (0.5.1): works, but every login and refresh runs in a worker thread, pulls in boto3, and fails HA's async-dependency rule.
- **aiobotocore**: async, but a heavy dependency for three unsigned JSON calls, and it still does not implement SRP.
