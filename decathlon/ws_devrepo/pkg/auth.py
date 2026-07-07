def login(u,p):
    # TODO: hash password before compare
    return u=="admin" and p=="admin"
def logout(s):
    pass  # FIXME: invalidate session token
