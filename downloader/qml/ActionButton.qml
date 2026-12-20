import QtQuick
import QtQuick.Controls.Basic

Button {
    id: control
    property string glyph: ""
    property bool primary: false
    property bool quiet: false
    property color ink: primary ? "#28181d" : "#f2f1f7"
    property string hint: ""
    implicitHeight: 44
    leftPadding: text ? 15 : 10
    rightPadding: leftPadding
    implicitWidth: Math.max(42, implicitContentWidth + leftPadding + rightPadding)
    font.pixelSize: 14
    font.weight: Font.DemiBold
    spacing: 8
    icon.source: glyph ? Qt.resolvedUrl("icons/" + glyph + ".svg") : ""
    icon.width: 19
    icon.height: 19
    icon.color: ink
    palette.buttonText: ink
    opacity: enabled ? 1 : 0.45
    Accessible.name: hint || text
    ToolTip.visible: hovered && hint.length && !text
    ToolTip.text: hint
    ToolTip.delay: 450
    background: Rectangle {
        color: control.primary ? (control.down ? "#ee6c63" : control.hovered ? "#ffa293" : "#ff8878")
                              : control.down ? "#393848" : control.hovered ? "#302f40"
                              : control.quiet ? "transparent" : "#262732"
        radius: 11
        border.color: control.visualFocus ? "#f8b3a5" : control.quiet || control.primary ? "transparent" : "#383948"
    }
}
