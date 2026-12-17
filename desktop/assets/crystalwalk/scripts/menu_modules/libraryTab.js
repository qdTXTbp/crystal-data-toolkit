/*global define*/
'use strict';

// Dependecies

define([
    'jquery',
    'jquery-ui',
    'pubsub',
    'underscore'
], function(
    jQuery,
    jQuery_ui,
    PubSub, 
    _
) 
{ 
    // Offline mode keeps local JSON import and the original file exporters.
    // Module References //
    var $setUIValue = undefined;
    var $getUIValue = undefined;
    var $tooltipGenerator = undefined;
    var $messages = undefined;
    var $disableUIElement = undefined;
    var $notesTab = undefined;
    var $userDialog = undefined;
    var html = undefined;
    var menu = undefined;
    
    // Contructor //
    function libraryTab(argument) {
        
        var _this = this;
        
        if (!(_.isUndefined(argument.setUIValue))) $setUIValue = argument.setUIValue;
        else return false;
        if (!(_.isUndefined(argument.getUIValue))) $getUIValue = argument.getUIValue;
        else return false;
        if (!(_.isUndefined(argument.tooltipGenerator))) $tooltipGenerator = argument.tooltipGenerator;
        else return false;
        if (!(_.isUndefined(argument.messages))) $messages = argument.messages;
        else return false;
        if (!(_.isUndefined(argument.notesTab))) $notesTab = argument.notesTab;
        else return false;
        if (!(_.isUndefined(argument.userDialog))) $userDialog = argument.userDialog;
        else return false;
        if (!(_.isUndefined(argument.disableUIElement))) $disableUIElement = argument.disableUIElement;
        else return false;
        if (!(_.isUndefined(argument.html))) html = argument.html;
        else return false;
        if (!(_.isUndefined(argument.menu))) menu = argument.menu;
        else return false;
        
        // Save Project Section //
        
        // Tags //
        html.library.project.tags.tagit({
            placeholderText: 'Type your tags'   
        });
        
        // Export JSON //
        html.library.json.export.on('click', function(){
            var details = readDetails();
            if (details !== false) PubSub.publish('menu.export_json', details);
        }); 
        
        // SnapShot //
        html.library.png.toggler.on('click', function(){
            if (html.library.png.target.is(':visible'))
            {
                html.library.png.target.slideUp('fast');
                html.library.png.options.slideUp('fast');
                jQuery(this).removeClass('active');
            }
            else
            {
                html.library.png.target.slideDown('fast');
                html.library.png.options.slideDown('fast');
                jQuery(this).addClass('active');
            }
            return false;
        });
        html.library.png.lowRes.on('click',function(){
            var arg = {
                type: 'png',
                resolution: 'low',
                pngOptions: getPNGOptions()
            };
            PubSub.publish('menu.export_png', arg);
        });
        html.library.png.mediumRes.on('click',function(){
            var arg = {
                type: 'png',
                resolution: 'medium',
                pngOptions: getPNGOptions()
            };
            PubSub.publish('menu.export_png', arg);
        });
        html.library.png.highRes.on('click',function(){
            var arg = {
                type: 'png',
                resolution: 'high',
                pngOptions: getPNGOptions()
            };
            PubSub.publish('menu.export_png', arg);
        });
        html.library.png.frameIT.on('click',function(){
            var value = undefined;
            (html.library.png.frameIT.hasClass('active')) ? value = false : value = true;
            $setUIValue.setValue({
                frameIT:{
                    value:value
                }
            });
        });
        html.library.png.printMode.on('click',function(){
            var value = undefined;
            (html.library.png.printMode.hasClass('active')) ? value = false : value = true;
            $setUIValue.setValue({
                printMode:{
                    value:value
                }
            });
        });

        // Tooltips //
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'lowPNG',
            'placement': 'top',
            'message': $messages.getMessage(25)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'mediumPNG',
            'placement': 'top',
            'message': $messages.getMessage(26)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'highPNG',
            'placement': 'top',
            'message': $messages.getMessage(27)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'frameIT_png',
            'placement': 'top',
            'message': $messages.getMessage(33)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'qr_png',
            'placement': 'top',
            'message': $messages.getMessage(34)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'print_png',
            'placement': 'top',
            'message': $messages.getMessage(35)
        });
        
        // STL //
        html.library.stl.toggler.on('click', function(){
            if (html.library.stl.target.is(':visible'))
            {
                html.library.stl.target.slideUp('fast');
                jQuery(this).removeClass('active');
            }
            else
            {
                html.library.stl.target.slideDown('fast');
                jQuery(this).addClass('active');
            }
            return false;
        });
        html.library.stl.lowRes.on('click',function(){
            $setUIValue.setValue({
                '3DPrinting':{
                    publish:{
                        threeD:true,
                        resolution: 'low'
                    }
                }
            });
        });
        html.library.stl.mediumRes.on('click',function(){
            $setUIValue.setValue({
                '3DPrinting':{
                    publish:{
                        threeD:true,
                        resolution: 'medium'
                    }
                }
            });
        });
        html.library.stl.highRes.on('click',function(){
            $setUIValue.setValue({
                '3DPrinting':{
                    publish:{
                        threeD:true,
                        resolution: 'high'
                    }
                }
            });
        });

        // OBJ exporter
        html.library.obj.toggler.on('click', function(){
            if (html.library.obj.target.is(':visible'))
            {
                html.library.obj.target.slideUp('fast');
                jQuery(this).removeClass('active');
            }
            else
            {
                html.library.obj.target.slideDown('fast');
                jQuery(this).addClass('active');
            }
            return false;
        });
        html.library.obj.lowResOBJ.on('click',function(){
            $setUIValue.setValue({
                'objExporting':{
                    publish:{
                        threeD:true,
                        resolution: 'low'
                    }
                }
            });
        });
        html.library.obj.mediumResOBJ.on('click',function(){
            $setUIValue.setValue({
                'objExporting':{
                    publish:{
                        threeD:true,
                        resolution: 'medium'
                    }
                }
            });
        });
        html.library.obj.highResOBJ.on('click',function(){
            $setUIValue.setValue({
                'objExporting':{
                    publish:{
                        threeD:true,
                        resolution: 'high'
                    }
                }
            });
        });

        // Tooltips //
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'lowSTL',
            'placement': 'top',
            'message': $messages.getMessage(25)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'mediumSTL',
            'placement': 'top',
            'message': $messages.getMessage(26)
        });
        $tooltipGenerator.addOnHoverTooltip({
            'target': 'highSTL',
            'placement': 'top',
            'message': $messages.getMessage(27)
        });
        
        // Open JSON File //
        html.library.json.open.on('click', function(){
            html.library.json.openDialog.trigger('click');
        });
        html.library.json.openDialog.change(function(event){
            var f = event.target.files[0];  
            if (f) {
                var r = new FileReader();
                // Once the file is upload //
                r.onload = function(e) {  
                    var st = JSON.parse(e.target.result);  
                    PubSub.publish('menu.open_json', st);
                }
                r.readAsText(f);
            } 
            else {
                // Display Error Message //
                $userDialog.showErrorDialog({ messageID: 31, code: '402' });
            }
        });
        
    };
    // Read mandatory project details before allowing any save/open process //
    function readDetails(){
        var details = {};
        
        // Gather Library Form Data //
        details.name = html.library.project.name.val();
        details.description = html.library.project.description.val();
        details.tags = html.library.project.tags.tagit("assignedTags");
        
        // Gather App UI State //
        details.app = $getUIValue.getAppState();
        details.notes = $notesTab.getNotes();
        details.atomList = menu.getAtomList();
        
        // Require project name before moving on //
        if (details.name !== '') return details;
        else {
            $tooltipGenerator.showTooltip({
                'target': 'projectName',
                'placement': 'top',
                'message': $messages.getMessage(28)
            });
            html.library.project.name.focus();
            return false;
        }
    };
    
    // Read Enabled PNG Options //
    function getPNGOptions(){
        var result = {};
        (html.library.png.frameIT.hasClass('active')) ? result.frameIT = true : result.frameIT = false;
        result.qrCode = false;
        (html.library.png.printMode.hasClass('active')) ? result.printMode = true : result.printMode = false;
        return result;
    };
    
    // Preserve the legacy restore API without constructing online links.
    libraryTab.prototype.updateLibrary = function () {};
    libraryTab.prototype.restoreQR = function () {};

    return libraryTab;
});