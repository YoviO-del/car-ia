from fastapi import HTTPException, Request


def get_profile(request: Request):
    uid = request.session.get("linkedin_id")
    if not uid:
        raise HTTPException(401, "Sign in with LinkedIn")
    return {"user_id": uid, "name": request.session.get("name")}
