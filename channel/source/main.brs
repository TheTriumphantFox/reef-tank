' Reef Tank, a screensaver for Roku.
' RunScreenSaver is what the Roku calls when the screensaver starts. A screensaver has no Main()
' and no title= in its manifest (Roku's screensaver doc, read 2026-11-27): either one makes the
' package a channel, which keeps it out of Settings > Theme > Screensavers.

sub RunScreenSaver()
    screen = CreateObject("roSGScreen")
    port = CreateObject("roMessagePort")
    screen.setMessagePort(port)
    screen.CreateScene("AquariumScene")
    screen.show()
    while true
        msg = wait(0, port)
        if type(msg) = "roSGScreenEvent" and msg.isScreenClosed() then return
    end while
end sub
