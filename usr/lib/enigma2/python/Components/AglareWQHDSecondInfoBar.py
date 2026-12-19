"""Keep Aglare's two fixed EPG rows in sync with openATV's paging controls."""


def bindDescriptions(screen):
    # A skin reload creates new renderer instances on the same dialog.
    previous = getattr(screen, "_aglareReleaseDescriptions", None)
    if previous:
        previous()

    current = screen["epg_description"]
    following = screen["FullDescription"]
    setEvent = screen.setEvent
    pageUp, pageDown = current.pageUp, current.pageDown
    labels = (current, following)

    def origin(widget):
        pos = widget.instance.position()
        return pos.x(), pos.y()

    origins = {origin(label) for label in labels}
    running = [r for r in screen.renderer if type(r).__name__ == "AglareRunningText"
               and r.instance is not None and origin(r) in origins]
    # ALL1 already has two opaque backplates under the asynchronous artwork.
    # Raising those plates keeps late poster callbacks from obscuring a page.
    plates = [w for w in screen.additionalWidgets if w.instance is not None
              and origin(w) in origins and dict(w.skinAttributes).get("zPosition") == "2"]

    def automatic():
        current.hide()
        following.hide()
        for plate in plates:
            plate.instance.setZPosition(2)
        for renderer in running:
            renderer.show()

    def manual():
        for renderer in running:
            renderer.hide()
        for plate in plates:
            plate.instance.setZPosition(100)
        for label in labels:
            if plates:
                label.instance.setZPosition(101)
            label.show()

    def update(event):
        # The core sets both ScrollLabels from the selected event and reverses
        # epglist on Previous/Next. Keep times, posters and titles in broadcast order.
        setEvent(event)
        if event is None:
            return
        events = sorted(screen.epglist, key=lambda item: item.getBeginTime())
        if len(events) < 2:
            following.setText("")
            return
        now, nxt = events[:2]
        if event is nxt:
            screen["channel"].setText(now.getEventName())
            following.setText(current.getText())
            current.setText(now.getExtendedDescription() or now.getShortDescription())
            manual()
        else:
            following.setText(nxt.getExtendedDescription() or nxt.getShortDescription())

    def up():
        manual()
        pageUp()

    def down():
        manual()
        pageDown()

    def release():
        screen.setEvent = setEvent
        current.pageUp, current.pageDown = pageUp, pageDown
        screen.onHide.remove(automatic)
        del screen._aglareReleaseDescriptions

    # openATV pages both labels in order. Switch once before the first call.
    screen.setEvent = update
    current.pageUp, current.pageDown = up, down
    screen._aglareReleaseDescriptions = release
    screen.onHide.append(automatic)
    automatic()
