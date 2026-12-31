    @server.tool()
    def testfrage(was: str, ctx: Context) -> str | InputRequiredResult:

        antwort = ctx.input_responses

        logger.debug("HIER MAN WAS GEHT! %s", ctx.request_state)

        if antwort is None:
            params = ElicitRequestFormParams(
                message=f"Where would you like to fly? {was}",
                requested_schema={
                    "type": "object",
                    "properties": {
                        "destination": {"type": "string"},
                        "leute": {"type": "integer", "default": 2},
                    },
                    "required": ["destination"],
                },
            )

            aktivity = ElicitRequestFormParams(
                message="welchen Aktivitäten möchtest Du erleben?",
                requested_schema={
                    "type": "object",
                    "properties": {
                        "art": {"type": "string"},
                    },
                    "required": ["art"],
                },
            )

            return InputRequiredResult(
                result_type="input_required",
                input_requests={
                    "reise_details": ElicitRequest(
                        method="elicitation/create",
                        params=params,
                    ),
                    "art": ElicitRequest(method="elicitation/create", params=aktivity),
                },
                request_state="sehr geheim!",
            )
        # else:
        logger.debug(f"ANTWORT VOM USER ===> {antwort}")

        reise_details = antwort["reise_details"]
        art = antwort["art"]

        if reise_details.action != "accept" or reise_details.content is None:
            return "Der User wollte keine Antwort geben!"

        details_str = reise_details.content["destination"]
        art_str = art.content["art"]

        return f"die Antwort ist {details_str} mit {art_str}"
