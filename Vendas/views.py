from django.shortcuts import render
from django.views.generic import TemplateView
from django.views import View
from django.shortcuts import render
from django.http import HttpResponseRedirect
from django.contrib import messages
from django.db.models import Sum
from django.db.models import F, ExpressionWrapper, DecimalField
from django.db.models import Q


from datetime import date, datetime, timedelta
from django.utils import timezone
import re
import logging

from .models import Venda
from Produtos.models import Produto
from Contas.models import MovimentacaoConta, Conta, Cartao, RecebimentoCartao
from Vendas.models import Cliente
from Compras.models import Compra, Deslocamento
from Servicos.models import Servico
from core.models import Alertas

# vendas/views.py
from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render

# Create your views here.

class FazerVendasView(TemplateView):
    template_name = 'fazervendas.html'
    def get_context_data(self, **kwargs):
        context = super(FazerVendasView, self).get_context_data(**kwargs)
        context['editarVenda'] = 0
        context['dataVenda'] = datetime.now().strftime("%d-%m-%Y")

        if self.request.GET.__contains__("venda_realizada"):
            context['venda_realizada'] = 1

        if self.request.GET.__contains__("cliente_sem_cadastro"):
            context['cliente_sem_cadastro'] = 1

        if self.request.GET.__contains__("idVenda"):
            vendas = Venda.objects.filter(identificadorVenda=self.request.GET["idVenda"],ativo=True)
            listarProdutosTemplate = []
            produto_vendido = []
            context['editarVenda'] = 1
            valor_total_venda = 0
            tipo_produto = {}
            ids_produtos = []
            for venda in vendas:
                preco_produto_subtotal = venda.quantidadeProduto * venda.precoProduto
                listarProdutosTemplate.append(
                    {
                     'idProduto': venda.produto_id,
                     'quantidadeProduto': venda.quantidadeProduto,
                     'precoProduto': venda.precoProduto,
                     'precoProdutoSubtotal': preco_produto_subtotal,
                     }
                )
                ids_produtos.append(venda.produto_id)
                #Adiciona o produto mesmo estando zerado no context. Mas apenas produtos vendidos.
                tipo_produto = Produto.objects.get(id=venda.produto_id)
                valor_total_venda = valor_total_venda + preco_produto_subtotal
                context['dataVenda'] = venda.criados.strftime('%d-%m-%Y')
                context['idCliente'] = venda.cliente_id
                context['identificadorVenda'] = venda.identificadorVenda
                context['venda_identificada'] = listarProdutosTemplate
                context['descricao'] = venda.descricao
                context['valor_total_venda'] = valor_total_venda
            if tipo_produto.categoria_id <= 4:
                context['produtos'] = Produto.objects.all().filter(categoria_id__lte=4).filter(Q(estoque__gt=0) | Q(id__in=ids_produtos)).order_by('NomeProduto')
                context['produtos_compra'] = Produto.objects.all().filter(categoria_id__lte=4).order_by('NomeProduto')
                context['aparelhos'] = 1
            if tipo_produto.categoria_id == 5:
                context['produtos'] = Produto.objects.all().filter(categoria_id=5).filter(Q(estoque__gt=0) | Q(id__in=ids_produtos)).order_by('NomeProduto')
            # Se houver recebimento de aparelho associada a Venda
            try:
                compra_venda = MovimentacaoConta.objects.get(identificadorVenda=self.request.GET["idVenda"], identificadorCompra__gt=0,ativo=True)
                listarProdutosCompraTemplate = []
                if compra_venda.identificadorCompra > 0:
                    compra = Compra.objects.get(identificadorCompra=compra_venda.identificadorCompra)
                    listarProdutosCompraTemplate = [{
                        'idProduto': compra.produto_id,
                        'quantidadeProduto': compra.quantidadeProduto,
                        'precoProduto': compra.precoProduto,
                        'precoProdutoSubtotal': str(compra.quantidadeProduto*compra.precoProduto),
                    }]
                context["compra_venda_identificada"] = listarProdutosCompraTemplate
                context['aparelhos'] = 1
                context['aparelho_comprado'] = 1
            except Exception as e:
                logging.warning(e)

        if self.request.GET.__contains__("id_cliente_cadastro"):
            listarProdutosTemplate = []
            identificadorVenda = 0
            valorCompraVenda = 0
            context['id_cliente_cadastro'] = int(self.request.GET["id_cliente_cadastro"])
            context['produtos'] = Produto.objects.all().order_by('NomeProduto')

        context['vendas'] = Venda.objects.all()
        context['mensagem'] = ''
        #Popular template
        context['clientes'] = Cliente.objects.filter().order_by('nomeCliente')

        if self.request.resolver_match.url_name == "fazervendaspecas":
            context['produtos'] = Produto.objects.all().filter(estoque__gte=1).filter(categoria_id=5).order_by('NomeProduto')
            try:
                servico = Servico.objects.get(identificador_servico=self.request.GET["identificador_servico"])
                context['identificador_servico'] = servico.identificador_servico
                context['descricao'] = servico.descricao
                context['imei'] = servico.imei
                context['data_criado'] = servico.criados
                context['cliente'] = servico.cliente.nomeCliente
            except:
                pass
        if self.request.resolver_match.url_name == "fazervendasaparelhos":
            context['produtos'] = Produto.objects.all().filter(estoque__gte=1).filter(categoria_id__lte=4).order_by('NomeProduto')
            context['produtos_compra'] = Produto.objects.all().filter(categoria_id__lte=4).order_by('NomeProduto')
            context['aparelhos'] = 1
        context['tipo_produto'] = self.request.resolver_match.url_name

        return context

    def post(self, request, *args, **kwargs):
        context = super(FazerVendasView, self).get_context_data(**kwargs)

        try:
            ultimaVenda = Venda.objects.order_by('-identificadorVenda')
            id = 0
            for identificador in ultimaVenda:
                id = identificador.identificadorVenda
                break
            proximaVenda = id + 1
        except:
            proximaVenda = 1

        cliente = self.request.POST.getlist('cliente')
        dataVenda = self.request.POST.getlist('dataVenda')
        produtos = self.request.POST.getlist('produto')
        quantidades = self.request.POST.getlist('qtde')
        quantidades_compra = self.request.POST.getlist('quantidade_compra')
        precos = self.request.POST.getlist('preco')
        precos_compra = self.request.POST.getlist('preco_compra')
        identificadorVenda = self.request.POST.getlist('identificadorVenda')
        identificador_servico = self.request.POST.getlist('identificador_servico')
        descricao = self.request.POST.getlist('descricao')
        gerar_compra = self.request.POST.get('gerar_compra')
        produtos_compra = self.request.POST.getlist('produto_compra')
        tipo_produto = self.request.POST.getlist('tipo_produto')
        dataModificada = re.sub(r'(\d{1,2})-(\d{1,2})-(\d{4})', '\\3-\\2-\\1', dataVenda[0])

        if identificador_servico == []:
            id_servico = 0
        else:
            id_servico = identificador_servico[0]

        if cliente[0] == "":
            return HttpResponseRedirect('/' + tipo_produto[0] + '/?cliente_sem_cadastro=1', context)
        contador = 0
        valorVenda = 0
        #Caso a entrada nova possua mais de um registro
        produtos_repetidos = []
        #Caso a entrada nova possua mais de 1 registro e a antiga possua apenas 1
        produtos_repetidos_unicos = []
        #Produtos removidos da venda
        produtos_removidos_venda = []
        quantidade_original_produto_vendido = 0

        # Desabilitando registro de Venda Salva caso função seja editar
        if identificadorVenda[0] != "":
            #Verificando se há algum produto que foi vendido e foi removido
            produtos_vendidos = Venda.objects.filter(identificadorVenda=identificadorVenda[0],
                                                  ativo=True)
            for produto_vendido in produtos_vendidos:
                produto_encontrado = 0
                for produto in produtos:
                    if produto_vendido.produto_id == int(produto):
                        produto_encontrado = 1
                if produto_encontrado == 0:
                    quantidadeOriginalEstoque = Venda.objects.get(identificadorVenda=identificadorVenda[0],
                                                              produto_id=produto_vendido.produto_id,ativo=True)
                    atualizarEstoque = Produto.objects.get(id=produto_vendido.produto_id)
                    atualizarEstoque.estoque = atualizarEstoque.estoque + quantidadeOriginalEstoque.quantidadeProduto
                    atualizarEstoque.save()
                    produtos_removidos_venda.append(produto_vendido.produto_id)

            for produto in produtos:
                try:
                    for produto_repetido_unico in produtos_repetidos_unicos:
                        if produto_repetido_unico == produto:
                            produto = -1
                            continue
                    if produto == -1:
                        continue
                    #ignore se a linha for em branco
                    try:
                        quantidadeOriginalEstoque = Venda.objects.get(identificadorVenda=identificadorVenda[0],
                                                              produto_id=produto,ativo=True)
                        atualizarEstoque = Produto.objects.get(id=produto)
                        atualizarEstoque.estoque = atualizarEstoque.estoque + quantidadeOriginalEstoque.quantidadeProduto
                        atualizarEstoque.save()
                        produtos_repetidos_unicos.append(produto)
                    except:
                        continue
                except:
                    for produto_repetido in produtos_repetidos:
                        if produto_repetido == produto:
                            produto = -1
                            continue
                    if produto == -1:
                        continue

                    try:
                        venda_original = Venda.objects.filter(identificadorVenda=identificadorVenda[0],
                                                              produto_id=produto, ativo=True).aggregate(Sum('quantidadeProduto'))
                        quantidade_original_produto_vendido = int(venda_original["quantidadeProduto__sum"])
                    except:
                        quantidade_original_produto_vendido = 0

                    atualizarEstoque = Produto.objects.get(id=produto)
                    atualizarEstoque.estoque = atualizarEstoque.estoque + quantidade_original_produto_vendido
                    atualizarEstoque.save()
                    produtos_repetidos.append(produto)

            Venda.objects.filter(identificadorVenda=identificadorVenda[0]).update(ativo=False)
            proximaVenda = identificadorVenda[0]

            #Se algum aparelho foi recebido na venda que está sendo editada desfazer o processo
            try:
                compras_em_venda = MovimentacaoConta.objects.filter(identificadorVenda=identificadorVenda[0],ativo=True)
                for compra in compras_em_venda:
                    if compra.identificadorCompra != "0":
                        remover_produto_compra = Compra.objects.filter(identificadorCompra=compra.identificadorCompra)
                        for produto_comprado in remover_produto_compra:
                            atualizarEstoque = Produto.objects.get(id=produto_comprado.produto_id)
                            atualizarEstoque.estoque = atualizarEstoque.estoque - produto_comprado.quantidadeProduto
                            atualizarEstoque.save()
                        Compra.objects.filter(identificadorCompra=compra.identificadorCompra).update(ativo=False)
                    compra.ativo = False
                    compra.save()
            except:
                pass

        # Salvando Venda
        contador = 0
        estoque_anterior = 0
        for produto in produtos:
           if precos[contador] != "" and quantidades[contador] != "":
                #Removendo do estoque
                atualizarEstoque = Produto.objects.get(id=produto)
                estoque_anterior = atualizarEstoque.estoque
                atualizarEstoque.estoque = atualizarEstoque.estoque - int(float(quantidades[contador]))
                atualizarEstoque.save()
                #Calculando o lucro
                compras_produto = Compra.objects.filter(produto_id=atualizarEstoque.id, ativo=True).order_by('-id')
                estoque = estoque_anterior
                quantidade_produto_venda = float(quantidades[contador])
                preco_venda = re.sub(r'\.', '', precos[contador]).replace(',', '.')
                lucro = 0
                dados_compras = []
                for compra in compras_produto:
                    frete_deslocamento = 0
                    try:
                        deslocamentos = Deslocamento.objects.filter(identificadorCompra=compra.identificadorCompra)
                        for deslocamento in deslocamentos:
                            if deslocamento.idMovimentacaoConta != None:
                                trecho_frete = MovimentacaoConta.objects.get(id=deslocamento.idMovimentacaoConta)
                                frete_deslocamento = frete_deslocamento + trecho_frete.valorDebito * trecho_frete.cotacaoDolar
                    except:
                        pass
                    quantidade_produto_total_compra = Compra.objects.filter(
                            identificadorCompra=compra.identificadorCompra).aggregate(Sum('quantidadeProduto'))
                    frete_medio_produto = frete_deslocamento / quantidade_produto_total_compra["quantidadeProduto__sum"]

                    if (estoque > compra.quantidadeProduto):
                        dados_compras.append({
                            'id_compra': compra.id,
                            'quantidade_produto': compra.quantidadeProduto,
                            'preco_produto': compra.precoProduto,
                            'valor_dolar_medio': compra.valorDolarMedio,
                        })
                        estoque = estoque - compra.quantidadeProduto
                    else:
                        dados_compras.append({
                            'id_compra': compra.id,
                            'quantidade_produto': estoque,
                            'preco_produto': compra.precoProduto,
                            'valor_dolar_medio': compra.valorDolarMedio,
                        })
                        break

                for dado_compra in reversed(dados_compras):
                    if (quantidade_produto_venda <= dado_compra['quantidade_produto']):
                        lucro = lucro + quantidade_produto_venda  * (float(preco_venda) -
                                                                (dado_compra['preco_produto'] * dado_compra['valor_dolar_medio'] + frete_medio_produto) )
                        break
                    else:
                        lucro = lucro + dado_compra['quantidade_produto']  * (float(preco_venda) -
                                                                (dado_compra['preco_produto'] * dado_compra['valor_dolar_medio'] + frete_medio_produto) )
                        quantidade_produto_venda = quantidade_produto_venda - dado_compra['quantidade_produto']

                #Cadastrando Venda
                if produto != 0:
                    formVenda = Venda(
                                 criados=str(dataModificada),
                                 quantidadeProduto=quantidades[contador],
                                 precoProduto=preco_venda,
                                 identificadorVenda=str(proximaVenda),
                                 cliente_id=cliente[0],
                                 produto_id=produto,
                                 lucro=lucro,
                                 descricao=descricao[0],
                                 usuario=request.user,
                                 identificador_servico=id_servico,
                    )
                    formVenda.save()

                valorVenda = valorVenda + float(preco_venda)*float(quantidades[contador])
                contador = contador + 1
        # Criando alerta
        mes_selecionado = str(timezone.now().month)
        ano_selecionado = str(timezone.now().year)
        vendas = Venda.objects.annotate(total=ExpressionWrapper(F("precoProduto") * F("quantidadeProduto"), output_field=DecimalField())).filter(criados__month=mes_selecionado).filter(criados__year=ano_selecionado).filter(usuario=request.user).filter(ativo=True).order_by('-id')
        faturado = 0
        for venda in vendas:
            faturado = faturado + venda.total

        context['mensagem'] = 'Venda Salva'

        if gerar_compra == "on":
            try:
                ultimaCompra = Compra.objects.last()
                proximaCompra = ultimaCompra.identificadorCompra + 1
            except:
                proximaCompra = 1
            contador = 0
            identificadorDolar = False
            cotacaoDolar = 1
            valorCompra = 0
            for produto in produtos_compra:
                if precos_compra[contador] != "" and quantidades_compra[contador] != "":
                    preco = re.sub(r'\.', '', precos_compra[contador]).replace(',', '.')
                    formCompra = Compra(
                    criados=str(dataModificada),
                    quantidadeProduto=quantidades_compra[contador],
                    precoProduto=preco,
                    identificadorCompra=str(proximaCompra),
                    fornecedor_id=0,
                    produto_id=produto,
                    descricao="Recebimento de Aparelho",
                    idLocalizacao_id=7,
                    conta_id=-1, #recebimento de aparelho
                    valorDolarMedio=float(cotacaoDolar)
                    )
                    valorCompra = valorCompra + float(preco) * float(quantidades_compra[contador])
                    formCompra.save()
                    #Atualizando o estoque
                    atualizarEstoque = Produto.objects.get(id=produto)
                    atualizarEstoque.estoque = atualizarEstoque.estoque + int(float(quantidades[contador]))
                    atualizarEstoque.save()
                    contador = contador + 1
            # Debitando da conta
            formMovimentacao = MovimentacaoConta(
                    criados=str(dataModificada),
                    contaDebito=-1,
                    valorDebito=valorCompra,
                    identificadorCompra=str(proximaCompra),
                    identificadorVenda=str(proximaVenda),
                    descricao="Recebimento de Aparelho",
                    cotacaoDolar=float(cotacaoDolar),
                    identificadorDolar=identificadorDolar,
            )
            formMovimentacao.save()

            ##Creditando aparelho recebido
            dataform = MovimentacaoConta(contaCredito_id=-1,
                                         criados=dataModificada,
                                         valorCredito=valorCompra,
                                         identificadorVenda=str(proximaVenda),
                                         descricao="Recebimento de Aparelho",
                                         identificadorDolar=False,
                                         )
            dataform.save()
        ##
        valorVenda = f"{valorVenda:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        faturado = f"{faturado:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        if identificadorVenda[0] != "":
            evento_venda = f"Venda atualizada por {request.user.first_name} no valor de R${valorVenda}. O total faturado do mês é de R${faturado}. Venda número {proximaVenda}"
            alerta = Alertas(
                criados=str(dataModificada),
                evento=evento_venda,
                usuario_id=request.user.id,
                icone="sale.svg"
            )
            alerta.save()
            return HttpResponseRedirect('/listarvendas/?venda_atualizada=1', context)
        else:
            if id_servico == 0:
                evento_venda = f"Venda feita por {request.user.first_name} no valor de R${valorVenda}. O total faturado do mês é de R${faturado}. Venda número {proximaVenda}"
                alerta = Alertas(
                    criados=str(dataModificada),
                    evento=evento_venda,
                    usuario_id=request.user.id,
                    icone="sale.svg"
                )
                alerta.save()
            if identificador_servico != []:
                return HttpResponseRedirect(f'/servicoemaberto/?peca_adicionada=1&identificador_servico_filtro={identificador_servico[0]}', context)

            return HttpResponseRedirect('/' + tipo_produto[0] + '/?venda_realizada=1', context)



    def get_template_names(self):
        if self.request.GET.get("funcao") == "modal":
            return ["detalhesvendamodal.html"]
        if self.request.GET.get("funcao") == "modalvenda":
            return ["fazervendasservicomodal.html"]
        return [self.template_name]

class ListarVendasView(TemplateView):

    template_name = 'listarvendas.html'

    def get_context_data(self, **kwargs):
        context = super(ListarVendasView, self).get_context_data(**kwargs)
        produtos_repetidos = []
        context['mensagem'] = ''
        if self.request.GET.__contains__("venda_atualizada"):
            context['mensagem'] = "Venda Atualizada"

        if self.request.GET.__contains__("idVenda"):
            if self.request.GET["funcao"] == "apagar":
                apagarvendas = Venda.objects.filter(identificadorVenda=self.request.GET["idVenda"],ativo=True)
                produto = 0
                for apagarvenda in apagarvendas:
                    #Retorna aparelhos pro estoque
                    try:
                        quantidadeOriginalEstoque = Venda.objects.get(identificadorVenda=self.request.GET["idVenda"],
                                                                  produto_id=apagarvenda.produto_id,
                                                                  ativo=True)
                        atualizarEstoque = Produto.objects.get(id=apagarvenda.produto_id)
                        atualizarEstoque.estoque = atualizarEstoque.estoque + quantidadeOriginalEstoque.quantidadeProduto
                        atualizarEstoque.save()
                    except:
                        for produto_repetido in produtos_repetidos:
                             if produto_repetido == apagarvenda.produto_id:
                                 produto = -1
                                 continue
                        if produto == -1:
                            produto = 0
                            continue
                        quantidadeOriginalEstoque = Venda.objects.filter(identificadorVenda=self.request.GET["idVenda"],
                                                              produto_id=apagarvenda.produto_id,
                                                             ativo=True).aggregate(Sum('quantidadeProduto'))
                        atualizarEstoque = Produto.objects.get(id=apagarvenda.produto_id)
                        atualizarEstoque.estoque = (atualizarEstoque.estoque +
                                                    quantidadeOriginalEstoque["quantidadeProduto__sum"])
                        atualizarEstoque.save()
                        produtos_repetidos.append(apagarvenda.produto_id)
                #Apaga venda (soft delete)
                Venda.objects.filter(identificadorVenda=self.request.GET["idVenda"]).update(ativo=False)
                MovimentacaoConta.objects.filter(identificadorVenda=self.request.GET["idVenda"]).update(ativo=False)
                #Se houver compra na venda a ser apagada também apagar compra (soft delete)
                compras_em_venda = MovimentacaoConta.objects.filter(identificadorVenda=self.request.GET["idVenda"])
                for compra in compras_em_venda:
                    if compra.identificadorCompra != "0":
                        remover_produto_compra = Compra.objects.filter(identificadorCompra=compra.identificadorCompra)
                        for produto_comprado in remover_produto_compra:
                            atualizarEstoque = Produto.objects.get(id=produto_comprado.produto_id)
                            atualizarEstoque.estoque = atualizarEstoque.estoque - produto_comprado.quantidadeProduto
                            atualizarEstoque.save()
                        Compra.objects.filter(identificadorCompra=compra.identificadorCompra).update(ativo=False)

        hoje = timezone.now().date()
        seis_meses_atras = hoje - timedelta(days=180)
        vendas = Venda.objects.filter(ativo=True, criados__gte=seis_meses_atras,identificador_servico=0).order_by('-identificadorVenda')

        listarVendasTemplate = []
        recebimentos = []
        identificadorVenda = 0
        valor_recebido_venda = 0
        for venda in vendas:
            if identificadorVenda != venda.identificadorVenda:
                vendaIdentificada = Venda.objects.filter(identificadorVenda=venda.identificadorVenda,ativo=True).order_by('-identificadorVenda')
                valorVendaTotal = 0
                for venda in vendaIdentificada:
                    valorVendaTotal = valorVendaTotal + venda.quantidadeProduto * venda.precoProduto
                recebimentos_venda = MovimentacaoConta.objects.filter(
                    identificadorVenda=venda.identificadorVenda,
                    identificadorCompra=0,
                    ativo=True)
                for recebimento_venda in recebimentos_venda:
                    recebimentos.append({
                            'valor_recebimento': recebimento_venda.valorCredito,
                            'data': recebimento_venda.criados,
                            'Credito': recebimento_venda.contaCredito,
                            'identificador_parcela': recebimento_venda.id,
                    })
                    valor_recebido_venda = valor_recebido_venda + recebimento_venda.valorCredito

                total_a_receber = valorVendaTotal - valor_recebido_venda
                listarVendasTemplate.append(
                    {
                        'idVenda': venda.identificadorVenda,
                        'cliente': venda.cliente,
                        'dataVenda': venda.criados,
                        'valorVenda': valorVendaTotal,
                        'recebimentos': recebimentos,
                        'total_a_receber': total_a_receber,
                     }
                )
                valor_recebido_venda = 0
                recebimentos = []
                identificadorVenda = venda.identificadorVenda
        context['listarVendas'] = listarVendasTemplate
        return(context)

    def post(self, request, *args, **kwargs):
        context = super(ListarVendasView, self).get_context_data(**kwargs)
        data_inicio = self.request.POST.getlist('data_inicio')
        data_fim = self.request.POST.getlist('data_fim')
        descricao = self.request.POST.get('descricao')
        identificadorVenda = 0
        valor_recebido_venda = 0
        listarVendasTemplate = []
        recebimentos = []
        vendas = Venda.objects.filter(
            ativo=True,
        ).order_by('-identificadorVenda')
        if data_inicio[0] and data_fim[0]:
            data_inicio = datetime.strptime(data_inicio[0], '%Y-%m-%d').date()
            data_fim = datetime.strptime(data_fim[0], '%Y-%m-%d').date()
            vendas = vendas.filter(
                criados__range=[data_inicio, data_fim]
            )
        if descricao:
            vendas = vendas.filter(descricao__icontains=descricao)
        for venda in vendas:
            if identificadorVenda != venda.identificadorVenda:
                vendaIdentificada = Venda.objects.filter(identificadorVenda=venda.identificadorVenda,ativo=True).order_by('-identificadorVenda')
                valorVendaTotal = 0
                for venda in vendaIdentificada:
                    valorVendaTotal = valorVendaTotal + venda.quantidadeProduto * venda.precoProduto
                recebimentos_venda = MovimentacaoConta.objects.filter(
                    identificadorVenda=venda.identificadorVenda,
                    identificadorCompra=0,
                    ativo=True)
                for recebimento_venda in recebimentos_venda:
                    recebimentos.append({
                            'valor_recebimento': recebimento_venda.valorCredito,
                            'data': recebimento_venda.criados,
                            'Credito': recebimento_venda.contaCredito,
                            'identificador_parcela': recebimento_venda.id,
                    })
                    valor_recebido_venda = valor_recebido_venda + recebimento_venda.valorCredito

                total_a_receber = valorVendaTotal - valor_recebido_venda
                listarVendasTemplate.append(
                    {
                        'idVenda': venda.identificadorVenda,
                        'cliente': venda.cliente,
                        'dataVenda': venda.criados,
                        'valorVenda': valorVendaTotal,
                        'recebimentos': recebimentos,
                        'total_a_receber': total_a_receber,
                     }
                )
                valor_recebido_venda = 0
                recebimentos = []
                identificadorVenda = venda.identificadorVenda
        context['listarVendas'] = listarVendasTemplate
        return render(request, 'listarvendas.html', context)

class ParcelasReceberView(TemplateView):

    template_name = 'parcelasareceber.html'
    def get_context_data(self, **kwargs):
        context = super(ParcelasReceberView, self).get_context_data(**kwargs)
        context['mensagem'] = ''

        if self.request.GET.__contains__("parcelarecebida"):
            context['mensagem'] = 'Parcela Recebida'
        if self.request.GET.__contains__("id"):
            if self.request.GET["funcao"] == "apagar":
                MovimentacaoConta.objects.filter(id=self.request.GET["id"]).delete()
                context['mensagem'] = "Recebimento Apagado"

        vendas = Venda.objects.order_by('-identificadorVenda').filter(ativo=True)

        listarVendasTemplate = []
        recebimentos = []
        identificadorVenda = 0
        valor_recebido_venda = 0
        for venda in vendas:
            if identificadorVenda != venda.identificadorVenda:
                vendaIdentificada = Venda.objects.filter(identificadorVenda=venda.identificadorVenda,ativo=True)
                valorVendaTotal = 0
                for venda in vendaIdentificada:
                    valorVendaTotal = valorVendaTotal + venda.quantidadeProduto * venda.precoProduto
                recebimentos_venda = MovimentacaoConta.objects.filter(
                    identificadorVenda=venda.identificadorVenda,
                    identificadorCompra=0,
                    ativo=True)

                for recebimento_venda in recebimentos_venda:
                    recebimentos.append({
                            'valor_recebimento': recebimento_venda.valorCredito,
                            'data': recebimento_venda.criados,
                            'Credito': recebimento_venda.contaCredito,
                            'identificador_parcela': recebimento_venda.id,
                    })
                    valor_recebido_venda = valor_recebido_venda + recebimento_venda.valorCredito
                total_a_receber = valorVendaTotal - valor_recebido_venda
                if total_a_receber > 0:
                    listarVendasTemplate.append(
                        {
                        'idVenda': venda.identificadorVenda,
                        'cliente': venda.cliente,
                        'dataVenda': venda.criados,
                        'valorVenda': valorVendaTotal,
                        'recebimentos': recebimentos,
                        'total_a_receber': total_a_receber,
                        }
                    )
                valor_recebido_venda = 0
                recebimentos = []
                valorVendaTotal = 0
                identificadorVenda = venda.identificadorVenda
        context['listarVendas'] = listarVendasTemplate
        return(context)

class ParcelasReceberModalView(TemplateView):

    template_name = 'parcelasarecebermodal.html'
    def get_context_data(self, **kwargs):
        context = super(ParcelasReceberModalView, self).get_context_data(**kwargs)
        context['mensagem'] = ''
        context['data_recebimento'] = datetime.now().strftime("%d-%m-%Y")
        venda_recebimento = Venda.objects.filter(identificadorVenda=self.request.GET["idVenda"],ativo=True)
        recebimentos_venda = MovimentacaoConta.objects.filter(identificadorVenda=self.request.GET["idVenda"], ativo=True)
        recebimento = 0
        for recebimento_venda in recebimentos_venda:
               recebimento = recebimento + recebimento_venda.valorCredito

        valor_venda_total = 0.0
        total_receber = 0.0

        for venda in venda_recebimento:
            valor_venda_total = valor_venda_total + venda.quantidadeProduto * venda.precoProduto
            total_receber = valor_venda_total - recebimento

            listarVendasTemplate = {
                'idVenda': venda.identificadorVenda,
                'cliente': venda.cliente.nomeCliente,
                'dataVenda': venda.criados,
                'valorVenda': valor_venda_total,
                'total_receber': total_receber,
            }

        context['listarVendas'] = listarVendasTemplate

        contasDetalhadas = Conta.objects.all().filter(id__gt=0)
        contaCredito = []
        for conta in contasDetalhadas:
            if conta.categoria_id <= 3 and conta.categoria_id >= 1:
                moeda = 'R$'
                contaCredito.append({'id': conta.id, 'nomeConta': conta.nomeConta})

        context['contaCredito'] = contaCredito
        return(context)

    def post(self, request, *args, **kwargs):

        context = super(ParcelasReceberModalView, self).get_context_data(**kwargs)
        agora = datetime.now()
        hoje = agora.strftime("%Y-%m-%d")
        data_recebimento = self.request.POST.getlist('data_recebimento')
        data_modificada = re.sub(r'(\d{1,2})-(\d{1,2})-(\d{4})', '\\3-\\2-\\1', data_recebimento[0])
        conta_recebimento = Conta.objects.get(id=self.request.POST.get('contaCredito'), ativo=True)
        taxa = 0
        if conta_recebimento.categoria_id == 1:
            conta_cartao = Cartao.objects.get(cartao=conta_recebimento.cartao)
            # Quando migrar para o Python 3.10 utilizar match(equivalente do switch em C)
            if self.request.POST.get("parcelaCartao") == "1":
                taxa = float(conta_cartao.taxa_cartao1)
            elif self.request.POST.get("parcelaCartao") == "2":
                taxa = float(conta_cartao.taxa_cartao2)
            elif self.request.POST.get("parcelaCartao") == "3":
                taxa = float(conta_cartao.taxa_cartao3)
            elif self.request.POST.get("parcelaCartao") == "4":
                taxa = float(conta_cartao.taxa_cartao4)
            elif self.request.POST.get("parcelaCartao") == "5":
                taxa = float(conta_cartao.taxa_cartao5)
            elif self.request.POST.get("parcelaCartao") == "6":
                taxa = float(conta_cartao.taxa_cartao6)
            elif self.request.POST.get("parcelaCartao") == "7":
                taxa = float(conta_cartao.taxa_cartao7)
            elif self.request.POST.get("parcelaCartao") == "8":
                taxa = float(conta_cartao.taxa_cartao8)
            elif self.request.POST.get("parcelaCartao") == "9":
                taxa = float(conta_cartao.taxa_cartao9)
            elif self.request.POST.get("parcelaCartao") == "10":
                taxa = float(conta_cartao.taxa_cartao10)
            elif self.request.POST.get("parcelaCartao") == "11":
                taxa = float(conta_cartao.taxa_cartao11)
            elif self.request.POST.get("parcelaCartao") == "12":
                taxa = float(conta_cartao.taxa_cartao12)
            elif self.request.POST.get("parcelaCartao") == "13":
                taxa = float(conta_cartao.taxa_cartao13)
            elif self.request.POST.get("parcelaCartao") == "14":
                taxa = float(conta_cartao.taxa_cartao14)
            elif self.request.POST.get("parcelaCartao") == "15":
                taxa = float(conta_cartao.taxa_cartao15)
            elif self.request.POST.get("parcelaCartao") == "16":
                taxa = float(conta_cartao.taxa_cartao16)
            elif self.request.POST.get("parcelaCartao") == "17":
                taxa = float(conta_cartao.taxa_cartao17)
            elif self.request.POST.get("parcelaCartao") == "18":
                taxa = float(conta_cartao.taxa_cartao18)
            elif self.request.POST.get("parcelaCartao") == "0":
                taxa = float(conta_cartao.taxa_debito)
            valor_recebimento = (1 - taxa / 100) * float(self.request.POST.get('valorRecebido').replace(".", "").replace(",", "."))
            dataform = RecebimentoCartao(conta_cartao_id=self.request.POST.get('contaCredito'),
                                     criados=data_modificada,
                                     valor=self.request.POST.get('valorRecebido').replace(".", "").replace(",", "."),
                                     parcelas=self.request.POST.get('parcelaCartao'),
                                     identificador_venda=self.request.POST.get('identificadorVenda'),
                                     valor_liquido=valor_recebimento
            )
            dataform.save()
        elif conta_recebimento.categoria_id == 2:
            #logging.warning("Depósito em real")
            valor_recebimento = float(self.request.POST.get('valorRecebido').replace(".", "").replace(",", "."))
        elif conta_recebimento.categoria_id == 3:
            #logging.warning("Espécie")
            valor_recebimento = float(self.request.POST.get('valorRecebido').replace(".", "").replace(",", "."))

        dataform = MovimentacaoConta(contaCredito_id=self.request.POST.get('contaCredito'),
                                     criados=data_modificada,
                                     contaDebito="0",
                                     valorCredito=valor_recebimento,
                                     identificadorVenda=self.request.POST.get('identificadorVenda'),
                                     descricao=self.request.POST.get('descricao'),
                                     identificadorDolar=False,
        )
        dataform.save()

        context['mensagem'] = "Recebimento Efetuado"
        #return super(TemplateView, self).render_to_response(context)
        return HttpResponseRedirect("/parcelasareceber/?parcelarecebida=1")


