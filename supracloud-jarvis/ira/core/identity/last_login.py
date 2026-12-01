"""Where a successful sign-in is stamped for the Trust Console (fail-soft, in Redis). A module of its
own so the sign-in route does not import the Trust Console's routes to learn one key."""
LAST_LOGIN_KEY = "ira:last_login"
