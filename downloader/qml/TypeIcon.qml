import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    property string kind
    implicitWidth: 42
    implicitHeight: 42
    radius: 12
    color: kind==="photo" ? "#3d2930" : kind==="video" ? "#302943" : "#243844"
    Button {
        anchors.centerIn: parent
        icon.source: Qt.resolvedUrl("icons/"+parent.kind+".svg")
        icon.width: 21
        icon.height: 21
        icon.color: parent.kind==="photo" ? "#ff9988" : parent.kind==="video" ? "#c4a4ff" : "#94d5e9"
        background: null
        focusPolicy: Qt.NoFocus
        enabled: false
    }
}
